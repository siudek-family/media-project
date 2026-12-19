# Proposal

## Why

On Linux a move or rename links the file under its new name and then removes the old name. On the OneDrive folder mounted in WSL the removal once failed, probably because another program held the file open: `2021/05/20210520_115351.jpg` was left as a second name of `20210520-115352.jpg`, the tool reported an error without a message, and the index then proposed the old name as the duplicate `20210520-115352-1.jpg`.

## What Changes

- When the old name cannot be removed, the new name is removed again, so the file keeps only its old name, and the tool fails with a message that says the file may be in use and to try again.
- When the new name cannot be removed either, the tool fails with a message that names both names and the one to remove by hand.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-file-move`: a failed move or rename leaves the file under one name.

## Impact

- `media_server/filesystem.py`: `_move_file`, used by `move_media_file` and `rename_media_file`.
- Windows, where a move is one `os.rename`, and case-only renames are unchanged.
