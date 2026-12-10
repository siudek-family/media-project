# Design

## Context

See proposal.md for motivation. One constant, `LIST_LIMIT` in `media_server/normalization.py`, is the default limit of `find_format_fixes` and `build_lists`; no caller in `media_server` overrides it. `build_lists` looks up capture dates in batches of `LOOKUP_BATCH` = 40 files, publishes partial lists after each batch, and stops early only after a batch in which the rename and the misplaced list are both truncated.

Until now the limit was smaller than a batch, so one batch could fill the rename list. With 50 it cannot.

## Goals / Non-Goals

**Goals:**
- Longer lists without reading more metadata in practice and without delaying the first proposals.

**Non-Goals:**
- Changing when a walk stops, or how lists are recomputed and published.

## Decisions

**D1. One constant for all three lists, raised to 50.** The lists are reviewed the same way, so one limit stays easiest to explain. Alternative: a setting in `config.json`. Rejected: nobody needs different values, and the tool description would have to state a limit it does not know.

**D2. `LOOKUP_BATCH` stays 40.** A full rename list now needs at least two batches, about 4 s instead of 2 s at the measured 1.9 s per batch. The first 40 proposals still appear after the first batch, as partial results. Alternative: raise the batch to 50 or more so that one batch can fill the list. Rejected: it would delay the first results and the reaction to a rename, because a computation is abandoned only between batches.

**D3. Worker tests follow the batch, not the limit.** Several cases in `tests/test_candidate_worker.py` hold the second batch and wait for a list of 20. They would wait forever for 50 entries, so while a batch is held they expect the 40 entries of the first one, not yet truncated. Cases about truncation get more than 50 files.

## Risks / Trade-offs

- [The walk reads more before it can stop early] → Misplaced files are rare in the deployed library, so the misplaced list seldom fills and the walk already reads nearly every candidate.
- [A larger response takes more of a client's context] → At most 150 entries, an estimated 25 KB for typical names; usually only one or two lists are long.
- [This change is archived before `list-candidates-during-scan`] → The delta modifies a requirement that only that change adds, and the other change's delta would put "first 20" back. Archive `list-candidates-during-scan` first.
