# Proposal

## Why

After every server start, `get_rename_candidates` returns empty lists with `state` `pending` until the first full pass ends, so no file can be proposed for renaming or relocation in the meantime. On the deployed library (64,186 files) that took 323 s on 2026-12-10, although the index already held files seconds after the start and renames and moves are already accepted during the pass. Reading capture dates then took more than 40 minutes, and the first computation was abandoned after 1434 s when the second full pass ended, apparently without any file having changed.

## What Changes

- Rename, misplaced and format-fix lists are computed from the files found so far while the first full pass is still running, and grow as the pass finds more files. Capture dates are read throughout the pass, so relocations appear as early as possible and not only renames.
- Files found by the first pass no longer abandon a running computation; the next one covers them. Renames, moves and other index changes still abandon it, as does the end of the first pass.
- A later full pass that changes no file no longer abandons a running computation.
- Lists computed before the first full pass ended are never reported as complete or current, and partial results keep being published until a computation that started after it has finished.
- Discovery visits folders in ascending path order, so the entries listed early are close to the final first 20.
- No change to the fields of the tool's response, the list limits, the naming rules, or what `rename_media_file` and `move_media_file` check.

Out of scope: keeping the index or the capture dates across restarts, and reading capture dates faster.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: candidate lists are available during initial discovery; which index changes abandon a computation; what the candidate tool reports before the first full pass has ended.
- `media-file-index`: discovery visits folders in path order; candidate metadata may be read while a pass runs, without the pass waiting for it.

## Impact

- `media_server/rename_candidates.py`: `CandidateWorker` computes during the first pass and distinguishes changes that abandon a computation from those that only schedule another.
- `media_server/knowledge/base.py` and `events.py`: listeners learn what kind of change happened.
- `media_server/filesystem.py`: order in which `walk_index` visits subdirectories.
- `media_server/server.py` (tool description), `README.md`, and the tests of these modules.
- The first full pass may take longer, because exiftool reads from the same mount meanwhile.
