# Design

## Context

See proposal.md for motivation. This design assumes `remove-live-change-notifications` is implemented: there is no watcher, no change hint, no debouncing of hints and no live notification state. The knowledge of a root is split between two classes:

- `index.py` `IndexView`: records, sorted keys, revision, per-extension totals and the lifecycle fields of every root, guarded by one lock; listeners are called after `publish` changes content and after `activity`, but not after `begin_pass`. Lifecycle rules live in conditions: `begin_pass` keeps an `error` state (only dropping verification), turns a verified `ready` root into `reconciling` and otherwise resets to `scanning`; `activity` refuses to replace `error` with `scanning` or `degraded`, appending their errors (capped at 101) without calling listeners.
- `index_coordinator.py` `IndexCoordinator`: besides the worker thread, the command queue and scheduling, it owns the acceptance rules: a global `_epoch`, exact path invalidations keyed by `(root_id, path)`, `_protected`, `_mutation_failures` per root, `_remove_unseen`, and the clearing of invalidations at the end of every pass.

The worker is already the single writer and the queue is already a mailbox, so the actor semantics exist; only the separation of roles is missing. The behavioural tests in `tests/test_index_coordinator.py` and the lifecycle and accounting tests in `tests/test_index.py` pin today's behaviour.

## Goals / Non-Goals

**Goals:**

- Every rule about what may be known about a root, and in which lifecycle state, lives in `RootKnowledge` and is testable without threads, time or a filesystem.
- `MediaIndexReconciler` decides when to observe and what to observe, but never whether an observation is accepted.
- Identical observable behaviour, including when listeners are called.

**Non-Goals:**

- Capture dates, checksums or rename candidates as part of the knowledge; `CaptureDateReader` and `CandidateWorker` stay as they are.
- Event sourcing or persistence; the full pass is the way knowledge is rebuilt.
- One thread or mailbox per root.
- Changing the order or timing of observations or the periodic schedule.

## Decisions

### Roles and names

```
                      +----------------------------------------+
 [MCP tool] --cmd---> | MediaIndexReconciler (1 thread, queue) |
                      |   scheduling, checkpoints              |
                      |   runs FilesystemObserver (I/O)        |
                      |        | facts and commands            |
                      |        v                               |
                      |   KnowledgeBase.dispatch(root, msg)    |
                      +--------+-------------------------------+
                               | lock held only for handle()
                               v
                      +----------------------------------------+
                      | RootKnowledge (one per root, pure)     |
                      |   records, keys, revision, totals      |
                      |   epoch, protections, mutation failure |
                      |   lifecycle state machine              |
                      +--------+-------------------------------+
                               | knowledge events
                               v
       reconciler reactions (ReconciliationNeeded), listeners (CandidateWorker)
```

- `RootKnowledge` (`media_server/knowledge.py`): the aggregate of one root.
- `KnowledgeBase` (`media_server/knowledge.py`): holds the `RootKnowledge` of every configured root, the lock and the listeners. `dispatch(root_id, message)` is called only by the reconciler thread; the query methods (`paths`, `snapshot_paths`, `record`, `status`, `stats`) keep the signatures of `IndexView` and are read from any thread. It replaces `IndexView`; `CandidateWorker` and `server.py` receive it in its place.
- `MediaIndexReconciler` (`media_server/media_index_reconciler.py`): today's `IndexCoordinator` minus the acceptance rules. `server.py` keeps the `media_index` attribute name and `_get_media_index()`.
- `FilesystemObserver`: a `Protocol` in `media_index_reconciler.py` with `walk_index` and `index_file_info`, satisfied by `MediaFileService` without changes.
- `media_index.py` (today's `index.py`) keeps the shared types (`FileMetadata`, `MediaIndexDiagnostic`, `MediaIndexState`, `MediaIndexConfiguration`) and the statistics summary; it no longer holds state. `knowledge.py` imports `media_index.py`, never the reverse, so module dependencies stay acyclic.
- Every index type and module takes the `Media` prefix (`IndexDiagnostic` becomes `MediaIndexDiagnostic`, `IndexMutationError` becomes `MediaIndexMutationError`, and so on), matching `MediaFileService` and the external `get_media_index_status`. Method names such as `walk_index` stay, and the `index` configuration key, tool names and status fields are untouched. Alternative: keep the bare `Index` prefix. Rejected: a new `MediaIndexReconciler` beside `IndexDiagnostic` would mix two conventions.

Alternative: a separate read model that copies records from knowledge events. Rejected: the records would exist twice, which for large libraries doubles the dict and key-list memory, and the aggregate needs the sorted keys for prefix queries and for finding unseen paths anyway.

### Aggregate style: Decider over mutable state

`RootKnowledge.handle(message) -> list[KnowledgeEvent]` first decides which events a message causes from the current state, then applies each event with a private `_evolve(event)`, the only code that changes state. This is the Decider pattern (`decide(command, state) -> events`, `evolve(state, event) -> state`), which is the functional form of an Axon aggregate, kept over mutable state.

Alternative: immutable state replaced on each event. Rejected: copying the record dict on every batch is too costly for roots with many files.

### Messages

Facts the reconciler reports about what it observed (each observation fact carries the token `as_of` of the pass that produced it):

- `PassStarted` → answers with the pass token; applies today's `begin_pass` rules.
- `FilesObserved(records, as_of)`: records seen by a pass; records of paths protected after `as_of` are ignored.
- `PathsObservedAbsent(paths, as_of)`: paths a complete observation did not see; ignored when a mutation failed after `as_of`, and protected paths are kept.
- `PassCompleted(as_of, timestamp)`, `PassIncomplete(as_of, diagnostics)`: both ignored when a mutation failed after `as_of`; a completed pass clears the mutation-failure marker.
- `PassCancelled`, `PassFailed(diagnostic)`.
- `WorkerFailed(diagnostic)`.

Commands:

- `AcknowledgeMutation(source, destination, record | None)`: protects both paths and moves the knowledge; the reconciler still completes the caller's `Future`.
- `MutationNotIndexed(destination)`: the destination could not be observed; marks the mutation failure at the current epoch, enters `error` and requests reconciliation.
- `ForgetProtections`: drops the protections of a root that has no active pass (sent when a pass ends, however it ends).

Knowledge events returned to the reconciler and the listeners: `FilesLearned`, `FilesUpdated`, `FilesForgotten` (together they advance `revision` and the extension totals), `StateChanged`, `ReconciliationNeeded`. `KnowledgeBase` calls the listeners when, and only when, `IndexView` called them today: after a content change and after a lifecycle change other than a pass start or an `error` absorbing `scanning` or `degraded`.

Each union of messages or events of `RootKnowledge` is a named type alias and is handled by a `match` statement whose exhaustiveness mypy enforces through the `exhaustive-match` error code, enabled for the whole project. A message type added to a union without a `case` therefore fails the type check. Alternative: `case _: assert_never(...)` in every `match`. Rejected as the default: it is boilerplate that a forgotten `match` silently lacks, while the error code checks every `match`; `assert_never` stays an option where a runtime failure is also wanted. The reconciler queue holds only `MutationCommand`, so it needs no union.

The reconciler keeps computing the unseen paths of a complete observation through `KnowledgeBase.paths(prefix)` and sends `PathsObservedAbsent` in batches with checkpoints between them, so mutations are still handled while a large deletion is applied and the lock is never held for a whole root. The aggregate keeps the decision of which of those paths may be forgotten.

### Per-root epochs

`_epoch`, the invalidation tables and the mutation-failure marker move into `RootKnowledge`, so each root counts its own epochs. Every comparison today is between values of the same root (invalidations are keyed by `(root_id, path)`, `_mutation_failures[root_id]` is compared with the epoch of a pass of that root), so no comparison changes its result.

Clearing protections changes slightly: today the end of any pass clears the invalidations of all roots; with per-root knowledge a root drops its protections at the end of its own pass. Passes run one root at a time and a protection only guards against observations older than it; a root without an active pass has no older observation in flight, and its next pass starts at a later epoch, so the result is the same.

### Lifecycle state machine

`RootKnowledge` holds the lifecycle as an explicit state machine; every transition is one case in `_evolve` with a test:

```
                 PassStarted                    PassCompleted
  [scanning] -----------------> [scanning] -------------------> [ready, verified]
                                    |                               |
                         PassIncomplete / PassCancelled     PassStarted
                                    v                               v
                              [degraded] <-- PassIncomplete -- [reconciling, verified]
                                                                    |
                                                     PassCompleted  |
                                                                    v
                                                           [ready, verified]

  any --- MutationNotIndexed / PassFailed / WorkerFailed ---> [error]
  [error] + PassStarted: stays error, verification dropped
  [error] + PassIncomplete / PassCancelled: stays error, errors appended (at most 101), no listener call
  [error] + PassCompleted: [ready, verified]
```

A `PassStarted` from any other state than `error` or verified `ready` resets to `scanning`, unverified, with no errors, as `begin_pass` does today.

### Threading

The thread model of the code this change starts from does not change; this section fixes who may do what. The MCP SDK runs synchronous tools in the anyio worker pool (`anyio.to_thread.run_sync`), not on the event loop.

```
 +------------------------------+
 | asyncio loop: HTTP, lifespan |
 +---------------+--------------+
                 |
                 v
 +------------------------------+   queries    +-----------------+
 | anyio worker pool: MCP tools |------------->| KnowledgeBase   |
 +---------------+--------------+              | lock            |
                 | MutationCommand             | RootKnowledge   |
                 | (blocks on Future)          +-----------------+
                 v                                ^        ^
 +------------------------------+   dispatch      |        |
 | media-index                  |-----------------+        |
 | MediaIndexReconciler         |                          |
 | single writer                |                          |
 +---------------+--------------+                          |
                 |                                         |
                 | listeners                               |
                 v                                         |
 +------------------------------+   queries                |
 | rename-candidates            |--------------------------+
 +---------------+--------------+
                 | read_tags
                 v
 +------------------------------+
 | exiftool-reader + process    |
 +------------------------------+
```

| Thread | Does | Never does |
|---|---|---|
| asyncio loop | HTTP transport; starts and stops the components in `index_lifespan` | touch knowledge |
| anyio worker pool | MCP tools: queries `KnowledgeBase`; rename and move change the filesystem, enqueue a `MutationCommand` and block on its `Future` | write knowledge |
| media-index (`MediaIndexReconciler`) | command queue, schedule, observer I/O, `dispatch`, listener calls; the only thread that changes `RootKnowledge` | — |
| rename-candidates (`CandidateWorker`) | own debounce, `KnowledgeBase` queries, exiftool reads | write knowledge |
| exiftool-reader | pumps the output of the exiftool process | — |

Locks:

| Lock | Guards | Held |
|---|---|---|
| `MediaIndexReconciler._queue_lock` | `_commands`, `_requested`, `_accepting`, `_next_full` | only to push or pop |
| `KnowledgeBase` lock | every `RootKnowledge` | by the writer for one `handle()`, by readers while they copy a result |
| `CandidateWorker`, `CaptureDateReader`, `ExiftoolClient` locks | each component's own state | briefly, inside the component |

Rules:

1. Single writer: only the media-index thread calls `dispatch`, so the order of knowledge changes is the order of calls on that thread and messages need no further synchronisation.
2. No I/O and no outward calls under a lock: `handle()` is pure, observation happens before `dispatch`, and listeners are called after the `KnowledgeBase` lock is released.
3. No lock is held while another component's lock is taken, so the components cannot deadlock each other; `CandidateWorker.notify` takes its own lock while the media-index thread holds none.
4. Readers get copies or immutable values: queries return copied lists (`paths`, `snapshot_paths`) or frozen `FileMetadata`, never references into the mutable aggregate.
5. Consistency spans one query: two queries may see different revisions, which is why `snapshot_paths` returns the revision with the paths and `CandidateWorker` uses it to detect stale results.

Blocking: an MCP rename or move waits until the media-index thread reaches a checkpoint (between scan batches of `batch_size` steps), so a single long I/O call delays every mutation. The synchronous installation of recursive watches, which blocked this thread for minutes on the 9p mount, is gone with `remove-live-change-notifications`.

Shutdown, in `index_lifespan` order: `MediaIndexReconciler.stop()` clears `_accepting` and sets the stop flag under `_queue_lock`, wakes the thread and joins; commands still queued fail with `MediaIndexMutationError`, so no MCP worker stays blocked on a `Future`. Then `CandidateWorker.stop()` and `ExiftoolClient.close()`.

## Risks / Trade-offs

- [A subtle acceptance rule changes while moving] → Move the rules before reshaping them; keep every test in `tests/test_media_index_reconciler.py` green at each step; port the lifecycle and accounting tests of `tests/test_index.py` to given/when/then tests of `RootKnowledge` before deleting `IndexView`.
- [Listener calls change, waking `CandidateWorker` more or less often] → Test the listener contract of `KnowledgeBase` explicitly against the cases listed above.
- [Per-root clearing of protections loses a mutation] → A test where a mutation lands on one root while another root is in a pass, followed by a pass of the first root, checks that the mutation is kept.
- [Lock contention from queries during dispatch] → `handle` does no I/O and the reconciler batches as today, so lock hold times stay as short as `IndexView.publish`.
- [Large rename diff hides logic changes] → Do every rename (`IndexCoordinator` to `MediaIndexReconciler`, the `Media` prefix, modules and test files) in one commit of its own, without logic changes.
