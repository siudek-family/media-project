# Design

## Context

See proposal.md for motivation. `CandidateWorker` (`media_server/rename_candidates.py`) recomputes the lists on its own thread. `KnowledgeBase` calls its listener without arguments after every content change and every pass outcome; `notify` then marks the worker dirty, and `_run` starts `_compute` after 2 s of quiet, at most 10 s after the first change. Two rules matter here:

- `_compute` returns at once until `full_pass_ended()`, so that exiftool does not compete with initial discovery (`propose-media-rename-candidates`).
- Any notification during a computation abandons it before the next lookup batch (`refresh-candidates-during-computation`, D1). Capture dates already read stay cached, so a restart replays them without exiftool.

Measured on the deployed library (64,186 files, drvfs/9p) on 2026-12-10:

| Event | Time |
| --- | --- |
| First full pass, without exiftool running | 323 s |
| Second full pass, with exiftool running throughout | 208 s |
| One exiftool batch of 40 files | 1.9 s on average, about 20 files/s |
| First computation, abandoned about 2 s after the second full pass ended | 1434 s |

The second pass probably profited from warm filesystem caches, so these numbers suggest, but do not prove, that exiftool slows a pass little.

Removing the first rule alone would not help: the first pass reports a batch of up to 128 files about every 0.6 s, and under the second rule each batch would abandon the computation, usually before it has read anything.

`walk_index` keeps a stack and takes the last subdirectory first, in whatever order `scandir` returned them. On a filesystem that lists names in order, that is descending, so the newest years are found first while the lists want the lowest paths.

## Goals / Non-Goals

**Goals:**
- First proposals within seconds of the start rather than after the first full pass.
- A long computation is abandoned only when that gives the user better lists sooner.

**Non-Goals:**
- An incremental list builder that resumes from a path. Restarts keep relying on the date cache.
- Reordering reads to find misplaced files first.
- Throttling exiftool during the first pass.

## Decisions

**D1. Listeners receive what happened; the worker decides what it means.** `KnowledgeBase.subscribe` takes a `Callable[[IndexChange], None]`, where `IndexChange` is a union of frozen classes without fields:

| Member | When | Worker's reaction |
| --- | --- | --- |
| `FilesDiscovered` | `ReportFilesObserved` changed content before the first full pass ended | schedule |
| `DiscoveryEnded` | the first full pass ended, with any outcome | supersede |
| `ContentChanged` | any other content change: a mutation, a light pass, a later full pass, removals | supersede |
| `StatusChanged` | a notifying state change without a content change, such as a later full pass ending | schedule |

`KnowledgeBase.handle` classifies once per command, from the command, the resulting events and `full_pass_ended` before and after, taken under its lock. If several members apply, the first that supersedes wins, so exactly one is sent. Discovery also ends when its pass cannot count because a mutation could not be indexed meanwhile, and when the index worker fails during it; otherwise the lists would stay provisional for another whole pass, or forever. *Schedule* requests another computation and leaves a running one alone; *supersede* also abandons the running one. The knowledge keeps stating facts and stays unaware of lists. Alternative: let the worker compare revisions. Rejected: a revision says that something changed, not whether a discovery batch or a rename changed it.

**D2. The debounce state gets a third member.** `_Quiet | _Dirty` becomes `_Quiet | _Scheduled(first, last) | _Superseded(first, last)` (the existing exception `_Superseded` is renamed to `_Abandoned`). Only the last one makes the lookup closure abandon the walk. A superseding change replaces `_Scheduled` with a new `_Superseded(now, now)` instead of inheriting its `first`: during discovery that time is usually long past, and the restart would not wait for a series of renames to settle. Scheduling changes leave `_Superseded` unchanged, so continuous discovery does not delay the restart after a rename to the 10 s cap. When `_due` reports a computation due, the state returns to `_Quiet` as today.

**D3. A computation is final only if discovery had ended when it started.** `_compute_lists` reads `full_pass_ended()` before it takes the path snapshot; that order can only misjudge a final computation as provisional, never the reverse. A provisional computation that finishes:

- publishes its lists but leaves `computed_revision` `None` and `state` `computing`, so `current` stays false and the next computation keeps publishing partial lists after each batch. Treating it as complete would freeze the lists for the whole next computation, possibly for tens of minutes;
- does not purge the date cache, because `rename_media_file` may have cached a file discovery has not reached;
- ends its span with the new outcome `partial`, and writes no "computed" log record.

`state` stays `pending` only until the first computation starts. No new `state` value is added: clients already treat `computing` with `verified` false as incomplete. Failures keep today's `unavailable`; the changes scheduled by discovery retry it.

**D4. The end of discovery supersedes.** A provisional computation may be working on a snapshot of a third of the library. Letting it finish would hold back the complete format-fix list, which needs paths only, and `current`. Restarting costs a replay of cached dates. A later pass ending without content changes has no such benefit and only schedules; that recomputation is still wanted, because files whose metadata could not be read are not cached and get another try.

**D5. Discovery walks in path order.** `walk_index` pushes subdirectories in descending order of their relative path followed by `/`, so they are popped ascending. The appended `/` matches how the index compares full file paths: `a b/x` sorts before `a/x`. Files directly in a folder are still reported before its subfolders; that deviates from strict path order only for files beside dated folders, which are rarely candidates. Light-pass subtree walks share the function and the order, which has no effect there. Alternative: visit `yyyy/MM` folders first. Rejected: it puts naming rules into the filesystem layer for little gain.

**D6. Metadata reading runs at full speed during the first pass.** The user chose early relocations over the fastest possible pass. Misplaced files are rare (the first one in the deployed library is in `2017/09`), so stopping at 20 rename proposals would leave relocations waiting for the pass. `build_lists` therefore keeps its stop rule. The traversal thread never waits for exiftool; they only share the disk.

Applying proposals needs no change. Mutations are handled between batches of the walk and protected from its older observations, and `rename_media_file` and `move_media_file` check the live folder. A name proposed while its folder is only partly indexed can therefore turn out to be taken; the rename is then refused and never overwrites.

## Risks / Trade-offs

- [The first full pass gets slower because exiftool shares the mount] → Accepted by the user; task 4.2 measures it. If it is much slower, limiting reads during discovery can be a separate change.
- [Lists change while discovery runs, and shrink briefly when a computation restarts] → Path-order discovery keeps the first entries stable, replaying cached dates takes seconds, and the lists are marked not current.
- [Repeated computations over a growing snapshot cost CPU] → Dates come from the cache, and computations are at least the debounce time apart unless one ran longer than that.
- [A rename or move during discovery restarts the computation] → Intended; otherwise the next files would not take the places of the applied ones.
- [A failed index update after a mutation no longer abandons the computation by itself] → It requests a full pass, whose content change does; until then every tool checks the live filesystem.
