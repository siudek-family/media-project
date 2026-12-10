# Design

## Context

See `proposal.md` for the motivation and `specs/media-file-move/spec.md` for the requirements.

- `MediaFileService.move_media_file` and `rename_media_file` (`media_server/filesystem.py`) both check the parent folders and then call `_move_file`, which checks confinement, links, the destination's parent folder and no overwrite, and places the file with `os.link` followed by `unlink`.
- `_mutate_media_file` (`media_server/server.py`) serves both tools: it notes the paths in the telemetry span, applies the naming rule to renames only, and waits for the index to acknowledge the change.
- The archived change `2026-12-08-enforce-normalized-media-names` left `move_media_file` unchanged and kept the naming policy out of `MediaFileService`.
- `get_rename_candidates` returns an `expected_folder` for a misplaced file directly in a month folder, and only `allowed_months` for one in an event folder.

## Goals / Non-Goals

**Goals:**

- A move that renames cannot be expressed, rather than being detected and refused.
- `expected_folder` can be passed to the move tool as it is.

**Non-Goals:**

- Changing `_move_file`, `rename_media_file` or the index coordinator.
- Moving several files in one call.
- Creating destination folders.

## Decisions

### D1. The tool takes a destination folder

`move_media_file(source_path, destination_folder)` builds the destination from the folder and the source's file name. There is no second name to compare, and a forgotten file name is no longer possible.

*Alternative:* keep `destination_path` and refuse a different file name. Existing calls would keep working, but the client would repeat a name that has only one valid value, and a destination such as `2007/01` would need its own error. *Alternative:* keep the parameter name `destination_path` and give it the new meaning. Rejected: an old-style call would look for a folder named like the file and fail with a confusing error.

### D2. Keeping the name lives in `MediaFileService`

This is not naming policy, which the earlier design keeps at the tool boundary. It defines what a move is, needs no metadata, and is the same in every zone. The service method changes its signature with the tool, and `_check_rename` is not involved.

### D3. The folder is checked before the file is placed

The service resolves `destination_folder` with the existing confinement and link checks, allowing the root. It refuses an empty string before resolving, because `Path("")` equals `Path(".")` and a missing value must not mean the root. It then requires an existing directory that is not the source's folder, and refuses a name that is already taken with a message that says so. `_move_file` still does its own checks, and `os.link` still refuses an entry that appears in between.

### D4. The source name is compared with the folder's entries

On the deployed Windows drive, `album/Photo.JPG` opens `album/photo.jpg`, and linking under the typed name would change its case. The service therefore requires the typed file name to be among the source folder's entries, using the existing `folder_entry_names`. This costs one directory listing per move.

*Alternative:* find the entry that matches without regard to case and use its name. Rejected: the index would then be told about a source path it does not hold, and the client would not learn that its path was wrong.

### D5. Both operations share the acknowledgement

`_mutate_media_file` no longer takes one destination argument that means different things. Each tool notes its own arguments and changes the file, and a shared helper waits for the index. For a move the span attribute is `media.destination_folder`, as the client sent it; a rename keeps `media.destination_path`.

### D6. The month rule is a pure function called by the tool

`check_move_folder(source_path, destination_folder)` in `media_server/normalization.py` sits next to `locate` and needs no filesystem access. It compares what follows `yyyy/MM` in both folders. `server.py` calls it before the service, as it does with the naming rule for renames, so `MediaFileService` stays free of dated-library policy and still accepts any existing folder, including the root. Violations raise `MoveRuleViolation`.

The comparison is exact, including case, so that a move cannot split one event over two spellings on a case-sensitive filesystem. It covers every depth below `yyyy/MM`, because "the same place in another month" needs no exception for the reserved zone.

*Alternative:* let the tool take only the target `yyyy/MM` and derive the rest. Nothing could then go wrong with the event folder, but the argument would no longer be the directory the file ends up in. Rejected because the user asked for a directory name.

## Risks / Trade-offs

- [Clients that send `destination_path` fail] → The error names the missing `destination_folder` argument, and nothing is moved. The tool description says that the name is kept.
- [A misplaced event file can only go to a folder of the same event, which often does not exist in the other month] → The server does not create folders. The user creates it outside the server, after which the move works at once, because folders are checked live.
- [A misplaced file whose name is taken in the right folder can be neither moved nor, in the dated library, renamed] → Accepted for now and listed in the proposal. The error says that the name is taken, and the user resolves it outside the server.
- [A file moved in from outside keeps a free-form name] → It then falls under the naming rule and appears in the rename candidates. A wrong date prefix it already had is trusted, as today.
- [A file moved into the wrong month folder from outside cannot be moved back out] → It can still be moved to another month.
- [A folder spelled with different case is still accepted on a case-insensitive filesystem] → Unchanged from today and listed as out of scope in the proposal.

## Migration Plan

Merge, rebuild the `media-mcp` container and reconnect MCP clients so that they load the new tool schema. No data changes. To roll back, deploy the previous image.
