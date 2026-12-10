# Proposal

## Why

`get_rename_candidates` lists at most 20 files per group. Fixes are reviewed and applied one list at a time, so a library with thousands of misnamed files takes many rounds of fetching, approving and waiting for a recomputation. Lists of 50 cut the number of rounds by more than half.

## What Changes

- `get_rename_candidates` lists up to 50 rename candidates, up to 50 misplaced files and up to 50 format fixes, instead of 20 each.
- A list is marked truncated when a 51st file qualifies, instead of a 21st.
- The fields of the response, the order of the lists, the naming rules, and what `rename_media_file` and `move_media_file` check stay the same. Both still handle one file per call.

Out of scope: a configurable limit, a separate limit per list, paging, and renaming or moving several files in one call.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: the maximum length of the three candidate lists and the point at which they are marked truncated.

## Impact

- `media_server/normalization.py` (the limit), `media_server/server.py` (tool description) and `README.md`.
- `tests/test_normalization.py` and `tests/test_candidate_worker.py`, including cases that rely on one metadata batch filling the rename list.
- A response grows to at most 150 entries, an estimated 25 KB for typical file names.
- Depends on `list-candidates-during-scan`, which changes the same capability and has to be archived first.
