# Proposal

## Why

The first computation of a root's candidate lists walks every file in month and event folders and reads its capture date with exiftool; on the `rodzinne` root (64 229 files) that takes a long time. While it runs, `get_rename_candidates` shows the partial lists, but they are frozen at the first ten proposals found: after the user applied all ten proposals in `2005/03`, the tool kept listing `2005/03/Obraz 025.jpg` … `Obraz 034.jpg` under their old names, and no further proposals could be obtained until the whole walk ended. The walk continues long after the rename-candidate list is full, because it only stops once the misplaced list is also full, and a root with few misplaced files is read to the end. The rename workflow (fetch ten, apply, fetch the next ten) stalls for the whole first computation.

## What Changes

- `get_rename_candidates` no longer returns an entry whose file is no longer in the index: a rename-candidate, misplaced or format-fix entry is omitted once the index no longer holds its relative path, in every state (partial, recomputing or ready).
- A change to the root's index during a computation abandons that computation; a new one starts from the current index once the changes settle. Capture dates read before the abandonment stay cached, so the new computation reaches the same point without reading those files again, and the next qualifying files take the places of the renamed ones.
- While a root has never had complete lists, the new computation keeps publishing partial lists, so the next ten proposals are available seconds after the renames rather than after the whole walk.
- No change to the tool's response shape, the list limits, ordering or truncation flags.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: the "Candidate lists follow index changes" requirement gains restart-on-change during a computation; the "Rename candidate tool" requirement gains the rule that entries for files no longer indexed are omitted.

## Impact

- `media_server/rename_candidates.py`: `CandidateWorker` abandons a computation when its root becomes dirty and filters entries against the index in `candidates()`.
- `media_server/knowledge/base.py`: possibly a batched path-membership check, if one `record` call per listed entry is not enough.
- Tests in `tests/test_candidate_worker.py`.
- No configuration or API change; the README paragraph on partial results is updated.
