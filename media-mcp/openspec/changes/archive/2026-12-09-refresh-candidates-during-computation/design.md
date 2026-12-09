# Design

## Context

`CandidateWorker` (`media_server/rename_candidates.py`) recomputes a root's lists on its own thread. The knowledge base calls `notify(root_id)` after every change to a root's records; `notify` marks the root dirty and `_run` starts `_compute` once the changes have been quiet for `debounce_seconds` (capped by `debounce_cap_seconds`). `_compute` takes one `snapshot_paths` and runs `build_lists` over it to the end. `build_lists` stops early only when both the rename-candidate and the misplaced lists are truncated, so on a root with few misplaced files it reads the capture date of every unprefixed file in month and event folders.

While a root has no complete lists (`computed_revision is None`), `progress` publishes a copy of the lists after each lookup batch. Once the rename-candidate list holds ten entries, later batches do not change it, so the published lists stay frozen at the ten entries found first, including any the user has since renamed. A notification that arrives during `_compute` only marks the root dirty again; it is processed after the whole walk.

`CaptureDateReader` caches each date by root, path, size and modification time, so a file read once is not read again while it is unchanged. A rename changes the path, so a renamed file is read again under its new name, but it is then prefixed and no longer looked up by `build_lists` at all.

## Goals / Non-Goals

**Goals:**
- A response never lists a file under a path the index no longer holds.
- After index changes during a computation, new lists reflect the current index within the debounce time plus the time to replay cached dates.

**Non-Goals:**
- Changing how far a complete walk goes (`build_lists` still runs until both metadata lists are truncated or the paths end); the long first walk stays, it is only no longer blocking.
- Making the list builder incremental (resuming a walk from a path after a change).
- Persisting the date cache across restarts.

## Decisions

**D1. Abandon a computation when its root becomes dirty.** The `lookup` closure in `_compute` already raises `_Stopped` when the worker stops. It also raises a new `_Superseded` when `root_id` is in `self._dirty`, checked before each batch. `_compute` catches it and returns without publishing a result; the root is still dirty, so `_run` starts a fresh `_compute` after the debounce with a new snapshot. The result state stays `computing` and the last published lists stay in place until the new computation publishes. Alternative: let the walk finish and recompute afterwards (today's behaviour). Rejected: on a large root it blocks the rename workflow for the whole first walk. Alternative: patch the running walk's snapshot in place. Rejected: the walk's order, collision sets (`FolderNames`) and truncation flags all depend on the snapshot; restarting is simpler and the cache makes it cheap.

**D2. Restarts rely on the date cache, not on resuming.** A restarted walk visits the same paths in the same order; files already read return their cached date without an exiftool call, so the walk reaches the abandoned position quickly and continues reading from there. No walk position is stored. Alternative: remember the last examined path and resume from it. Rejected: renames and additions before that path would be missed, and the first ten in path order would be wrong.

**D3. Filter entries against the index when answering.** `candidates()` drops every rename-candidate, misplaced and format-fix entry whose `relative_path` the knowledge base no longer holds (`view.record(...) is None`), at most 30 lookups per call. Truncation flags and `format_fixes_total` are returned as computed; the lists are already marked not current whenever the index revision moved past `computed_revision` or a computation is pending, which is always the case when an entry is filtered. This covers the debounce window and complete lists awaiting recomputation, not only partial ones. Alternative: filter in `progress` only. Rejected: complete lists are equally stale between a rename and the next recomputation.

**D4. Partial publication continues across restarts.** The `progress` rule is unchanged: while `computed_revision is None`, each batch of the restarted walk replaces the published lists. The first callbacks of a restarted walk may show fewer entries than before (format fixes only, then a growing candidate list) until the cached prefix is replayed; this lasts as long as reading cached dates, not exiftool, takes.

## Risks / Trade-offs

- [Continuous index changes keep abandoning computations, so lists never complete] → each restart replays cached dates and reaches further than the last; the debounce cap already bounds how long changes can postpone a start. A root changing faster than the cache can be replayed would also starve today's recomputation.
- [A restarted first walk briefly publishes shorter lists than the one it replaced] → accepted; it is shorter than the debounce and the lists are marked not current.
- [Abandoning on any notification also abandons a walk for an unrelated change, such as a light pass finding a file in another year] → accepted; the restart is cheap, and the result would otherwise be stale anyway.
