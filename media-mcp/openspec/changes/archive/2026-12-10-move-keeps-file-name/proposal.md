# Proposal

## Why

`move_media_file` takes a full destination path, so a move can also give the file a new name. This bypasses the naming rule that `rename_media_file` enforces in the dated library. It also turns a forgotten file name into a wrong one: moving `2006/12/a.mov` to `2007/01` when that folder does not exist creates a file named `01` in `2007`.

## What Changes

- **BREAKING** `move_media_file` takes `destination_folder` instead of `destination_path`. The file keeps its name, so a move can no longer rename. `rename_media_file` becomes the only tool that changes a file name.
- **BREAKING** A move changes only the `yyyy/MM` part of a file's folder: `2001/02/a.jpg` can go to any `yyyy/MM`, and `2001/02/Sylwester/a.jpg` only to `yyyy/MM/Sylwester`.
- **BREAKING** A file outside `yyyy/MM` folders, such as `import/a.jpg` or `2001/a.jpg`, can only go directly into a `yyyy/MM` folder. Nothing can be moved out of the dated folders.
- A move to a folder that does not exist is refused, including when its parent exists.
- A move is refused when the destination folder already holds an entry with the file's name. No suffix is added.
- A move is refused when the source file name is not spelled as it is on disk, because on a case-insensitive filesystem the move would otherwise change the case of the name.
- The result is still the file's new path relative to the media root.

Not part of this change:

- Cleaning up when the new name is created but the old one cannot be removed.
- Scheduling reconciliation when the index worker is unavailable after a move or rename.
- Index entries left behind when a folder is spelled with different case on a case-insensitive filesystem.
- Files that were already given a wrong name by an earlier move.
- Creating a missing destination folder, such as `2001/01/Sylwester`.
- Moving a misplaced file whose name is already taken in the right folder.

## Capabilities

### New Capabilities

- `media-file-move`: moving one file to the same place in another existing month, or into a month folder from outside, without changing its name, and the cases in which a move is refused.

### Modified Capabilities

None. `media-file-index` already covers how the index follows a move, and an exclusion marker still prohibits none, and `media-filename-normalization` covers only `rename_media_file`; neither changes.

## Impact

- `media_server/filesystem.py`: `MediaFileService.move_media_file`.
- `media_server/server.py`: the `move_media_file` tool signature and description, and `_mutate_media_file`.
- `media_server/normalization.py`, `media_server/errors.py`: the rule for allowed destination folders.
- `tests/test_filesystem.py`, `tests/test_normalization.py`, `tests/test_telemetry.py`, `tests/test_server.py`, `tests/test_media_filesystem_coordinator.py`: moves that rename or pass a full path.
- `.claude/skills/verify/`: the move calls in `drive.py` and a baseline remark.
- `README.md`: the operations list, "Rename and move" and the telemetry span attributes.
- MCP clients must send `destination_folder`. Clients that cached the old tool schema must reconnect.
