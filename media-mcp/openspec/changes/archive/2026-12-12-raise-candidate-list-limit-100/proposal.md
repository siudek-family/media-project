# Proposal

## Why

`get_rename_candidates` lists at most 50 files per group. Each list is reviewed, approved and applied in one round, followed by a recomputation, so a library with thousands of misnamed files still needs many rounds. In review, runs of files with the same pattern are collapsed into one decision row, so a list of 100 files adds few rows to review and about halves the number of rounds.

## What Changes

- `get_rename_candidates` lists up to 100 rename candidates, up to 100 misplaced files and up to 100 format fixes, instead of 50 each.
- A list is marked truncated when a 101st file qualifies, instead of a 51st.
- The fields of the response, the order of the lists, the naming rules, the size of metadata read batches, and what `rename_media_file` and `move_media_file` check stay the same. Both still handle one file per call.

Out of scope: a configurable limit, a separate limit per list, paging, and renaming or moving several files in one call.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: the maximum length of the three candidate lists and the point at which they are marked truncated.

## Impact

- `media_server/normalization.py` (the limit), `media_server/server.py` (tool description) and `README.md`.
- `tests/test_normalization.py` and `tests/test_candidate_worker.py`: the cases that fill or truncate a list.
- A response grows to at most 300 entries, an estimated 50 KB for typical file names, which is about 16k tokens in a client's context.
- The change `read-userdata-date` modifies other requirements of the same capability and has all its tasks done; archive it before this one.
