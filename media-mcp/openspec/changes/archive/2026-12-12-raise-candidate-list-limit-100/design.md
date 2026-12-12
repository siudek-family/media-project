# Design

## Context

See proposal.md for motivation. `LIST_LIMIT` in `media_server/normalization.py` is the default limit of `find_format_fixes` and `build_lists`, and no caller overrides it. `build_lists` reads capture dates in batches of `LOOKUP_BATCH` = 40 files at about 1.9 s per batch, publishes partial lists after each batch, and stops early only after a batch in which the rename list and the misplaced list are both truncated. This is the same mechanism the limit was raised from 20 to 50 in (`2026-12-10-raise-candidate-list-limit`).

## Goals / Non-Goals

**Goals:**
- Lists twice as long, with the first proposals appearing as quickly as now.

**Non-Goals:**
- Changing when a walk stops, the batch size, or how lists are recomputed and published.
- Shrinking the response (shorter field names, compact encoding).

## Decisions

**D1. One constant for all three lists, raised to 100.** This keeps the earlier decision that one limit is easiest to explain in the tool description. The misplaced and format-fix lists seldom reach the limit, so for them the longer limit costs almost nothing. Alternative: raise only the rename list. Rejected: it adds a second constant and a longer description for no practical gain.

**D2. `LOOKUP_BATCH` stays 40.** A full rename list now needs three batches (about 6 s) instead of two (about 4 s). The first 40 proposals still appear after the first batch as partial results, and a computation can still be abandoned within one batch after a rename. Alternative: a batch of 50, so that two batches fill the list. Rejected: it delays the first results and the reaction to index changes, and saves only one batch.

**D3. Tests keep following the batch, not the limit.** Worker cases that hold the second batch already expect the 40 entries of the first batch and do not depend on the limit. The cases whose subject is a full or truncated list need more than 100 qualifying files: in `tests/test_normalization.py` the truncation in path order, the early stop once both lists are truncated, reading on while one list is not truncated, the progress copies and the format-fix total; in `tests/test_candidate_worker.py` the cases that build 60 files and expect a full list of 50.

## Risks / Trade-offs

- [A larger response takes more of a client's context] → At most 300 entries, about 50 KB or 16k tokens, which is believed to be below Claude Code's default cap on MCP tool output (about 25k tokens, `MAX_MCP_OUTPUT_TOKENS`) but above its warning threshold (about 10k); these figures are not verified and are checked on the deployed library (tasks, workflow follow-up). In practice usually only the rename list is long, about 5–6k tokens. If the cap is hit, the fallback is to lower the constant again; it is one line.
- [The walk reads more before it can stop early] → Misplaced files are rare in the deployed library, so the walk already reads nearly every candidate; the extra reads are bounded by the cache by path, size and modification time.
- [Scenario name "More than twenty qualifying files" is out of date] → A MODIFIED delta cannot rename a scenario. The name stays, and its steps state 130 files and 100 listed.

## Migration Plan

Rebuild the `media-mcp` container and reconnect MCP clients. Rollback is setting the constant back to 50.
