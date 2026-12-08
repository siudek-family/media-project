# Design

## Context

The index worker is the only writer of `IndexView`. Each full pass of a root calls `IndexView.activity(root_id, "scanning")`, whose `verified` parameter defaults to `False`, so every pass resets verification regardless of what the previous pass established. `activity` already has one state-dependent rule: while a root is in `error`, a `scanning` or `degraded` update keeps the `error` state and appends errors instead of replacing them.

Periodic cycles are scheduled in `IndexCoordinator._due_roots`, which sets `_next_full = now + interval` at the moment a full cycle *starts*. `_run` then scans every root sequentially. When the cycle takes longer than the interval, `_next_full` is already in the past when the cycle ends, and the next cycle starts at once. The README says the interval runs after each cycle.

See proposal.md for the motivation and the specs delta for the required behavior.

## Goals / Non-Goals

**Goals:**
- A verified root stays verified while a later pass rechecks it.
- The configured interval is idle time between full cycles.

**Non-Goals:**
- Progress reporting for a pass (percentage, start time, duration). The observed need was to know when the first pass ends, which `verified` now answers.
- Changing the default interval or making it adaptive to pass duration.
- Changing how `degraded` and `error` are entered or cleared.

## Decisions

### Decide the pass state inside `IndexView`

Add `IndexView.begin_pass(root_id)`, which `_scan` calls instead of `activity(root_id, "scanning")`. Under the view lock it applies:

| Current state | New state | `verified` | Errors |
| --- | --- | --- | --- |
| `ready` (verified) | `reconciling` | `true` (kept) | kept |
| `error` | `error` (unchanged) | `false` | kept |
| `scanning`, `degraded` | `scanning` | `false` | cleared |

`last_success` is never touched by `begin_pass`. The end of a pass keeps using `activity` (`ready` with a timestamp, `degraded` or `error`), so a reconciling pass that fails drops `verified` exactly as today.

Why in the view rather than in the coordinator: the transition depends on the current state, and reading it and writing the new one under one lock keeps the rule in one place next to the existing `error` rule. Alternative: let the coordinator read `status()` and pass `verified=True`; rejected because it splits the rule across two classes and relies on the single-writer invariant to stay race-free.

### Overflow-triggered and mutation-recovery passes follow the same rule

A prompt pass requested after a notification overflow starts as `reconciling` when the root is `ready`. `verified` is documented as "the latest full observation succeeded in this process, never a real-time guarantee", and the index on a mount without notifications is equally unverified in real time between passes, yet reports `verified: true`. Marking the root unverified on overflow would reintroduce the flapping this change removes. A mutation index failure already puts the root in `error`, so its recovery pass stays `error` until it succeeds, unchanged.

### Measure the interval from the end of a full cycle

`_due_roots` sets `_next_full` to infinity when it hands out a full cycle, and `_run` sets `_next_full = time.monotonic() + interval` after the cycle's root loop finishes, in a `finally` so that a failing root does not stop periodic scheduling. Requests made via `request_reconciliation` during a cycle are still served by the next `_wait` call, because `_requested` is checked independently of `_next_full`. Notification setup retries stay tied to full cycles and therefore also follow the new timing.

Alternative: keep start-relative scheduling but skip a cycle when the previous one overran. Rejected: it still yields back-to-back passes whenever the duration is just over a multiple of the interval, and it contradicts the README.

## Risks / Trade-offs

- [Clients that test `state == "ready"` see `reconciling` as not ready] → The README and the status description tell clients to read `verified`; `reconciling` is additive, and the server has no versioned clients besides this repository's own skill and tests.
- [On mounts without notifications, a change can take up to one pass plus one interval to appear, instead of roughly one pass] → Accepted; the interval is configurable, and with ~20-minute passes the 60-second default adds little. Back-to-back passes also kept the disk busy continuously.
- [A root that stays `ready` while a long pass runs could show records the pass is about to remove] → Same as today between passes; removals still happen only after a completely successful pass.

## Migration Plan

No data or configuration migration. Deploy by rebuilding the `media-mcp` container. Rollback is a revert; clients ignore the extra state value either way.
