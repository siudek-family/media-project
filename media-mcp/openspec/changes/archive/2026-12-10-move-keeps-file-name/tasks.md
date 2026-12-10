# Tasks

## 1. Move keeps the file name

- [x] 1.1 Change `MediaFileService.move_media_file` to `(source_path, destination_folder)` following design D1-D4, and update the existing calls in `tests/test_filesystem.py` and `tests/test_media_filesystem_coordinator.py`, where the moves that also rename must keep the name; verify both files pass.
- [x] 1.2 Add `tests/test_filesystem.py` cases for the moves the service accepts (month folder, not yet normalized name, and, since the month rule belongs to the tool, folders outside the dated library and the media root) and for the refused destinations (missing folder with an existing parent, file, same folder, empty string); verify each refusal leaves the source in place and creates nothing.
- [x] 1.3 Add `tests/test_filesystem.py` cases for a taken name, an entry that appears after the check (it must fail if `os.link` is replaced by an overwriting call), a source name missing from the folder's entries although the file opens (simulated case-insensitive filesystem), absolute and `..` destinations, a linked destination folder, and a folder or link as the source; verify they pass.
- [x] 1.4 Change the `move_media_file` tool in `media_server/server.py` to `destination_folder`, split `_mutate_media_file` as in design D5, and say in the tool description that the name is kept, the folder must exist and nothing is overwritten; verify with `tests/test_server.py` cases for a successful move, a taken name, a call with the former `destination_path`, and the tool's input schema.
- [x] 1.5 Add a `tests/test_telemetry.py` case that a move's span has `media.source_path` and `media.destination_folder`; verify it passes.
- [x] 1.6 Update `README.md` (operations list, "Rename and move", telemetry span attributes) and verify no text there still says or implies that a move takes a full destination path or can rename.

## 2. Only the month changes

- [x] 2.1 Add `check_move_folder` and `MoveRuleViolation` following design D6, with `tests/test_normalization.py` cases for every allowed and refused combination in the spec requirement "A move changes only the month folder"; verify they pass.
- [x] 2.2 Call it from the `move_media_file` tool, describe the rule in the tool description and in `README.md`, and add a `tests/test_server.py` case in which `2001/02/Sylwester/a.jpg` is refused for `2001/01` and `2001/01/Ferie` and accepted for `2001/01/Sylwester`; verify it passes.

## 3. Integration checks

- [x] 3.1 Update the `move_media_file` calls in `.claude/skills/verify/drive.py`, add moves to a missing folder, to a folder outside `yyyy/MM` and of an event file to another level, note the changed signature in the `verify` skill's baseline remarks, and run its `happy` scenario; verify the move to a month folder succeeds and the others, including `/etc`, are refused.
- [x] 3.2 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.

## Workflow follow-up

- Rebuild the `media-mcp` container and reconnect MCP clients, then check that the tool lists `destination_folder`.
- Update the saved note that `move_media_file` needs a full path; it becomes wrong once the new container runs.
- Consider separate changes for the items the proposal leaves out: cleanup after a half-finished move, and reconciliation when the index worker is unavailable.
- Archive the change after review.
