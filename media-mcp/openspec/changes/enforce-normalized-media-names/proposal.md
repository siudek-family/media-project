# Proposal

## Why

`get_rename_candidates` proposes date-based names, but `rename_media_file` accepts any same-folder name, so nothing stops a client from applying a mistyped, wrongly dated or half-normalized name inside the dated library. The proposals themselves also leave spaces and mis-decoded Polish letters (`Å¼Ã³Å‚w`) in names, ignore event subfolders such as `2003/08/wakacje`, and never show files that already carry a date prefix but are not in the final form. Before renaming the library in bulk, the server needs a single definition of the correct name, and it must refuse any other rename in the dated folders.

## What Changes

- One normalization function defines the correct name of a file in the dated library: `yyyyMMdd-HHmmss[-N].` followed by the original stem, with UTF-8-read-as-Windows-1252 mojibake repaired, Unicode NFC applied, leading and trailing whitespace removed and every run of whitespace replaced by a single `_`, and the final extension in lower case. `get_rename_candidates` and `rename_media_file` both use it.
- The dated library covers files directly in `yyyy/MM` and files one level below it, in event subfolders (`yyyy/MM/<folder>/<file>`). A file directly in `yyyy/MM` must have a capture month equal to `MM`; a file in an event subfolder may also be from the following month, so `2006/12/sylwester` accepts December 2006 and January 2007.
- **BREAKING**: `rename_media_file` enforces the naming rule by zone:
  - In `yyyy/MM/<file>` and `yyyy/MM/<folder>/<file>`, the only accepted destination is the normalized name of the source. A source without a date prefix is checked against its capture date, read from the metadata cache or with one exiftool read, and is refused when the capture month is not allowed for its folder or no capture date is available. A source that already has a date prefix keeps that date and may only be renamed to its normalized form; no metadata is read. A source that is already normalized, or whose stem is empty after normalization, is refused.
  - In `yyyy/<file>` and anywhere deeper than one level below `yyyy/MM`, every rename is refused until a naming rule for those places is defined.
  - Everywhere else, renames remain unrestricted, as today.
- `get_rename_candidates` changes:
  - It also examines event subfolders and applies the following-month allowance there.
  - It proposes names built by the normalization function.
  - A misplaced file in an event subfolder is reported with its allowed months instead of a single expected folder.
  - A new third group, `format_fixes`, lists files that already have a date prefix but are not normalized, with their corrected names and an exact total count. This group is computed from paths alone, without reading metadata.
- `move_media_file` is unchanged.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: adds the normalization rule (whitespace, mojibake, NFC, lower-case extension), event subfolders with the following-month allowance, the `format_fixes` group with a total count, and a requirement that `rename_media_file` accept in dated folders only the normalized name, checked against the capture date. The purpose no longer says that the capability renames nothing.
- `media-file-index`: the requirement on metadata reads is widened so that `rename_media_file` may read the embedded date of the one file it is renaming, outside indexing, when the cache has no current entry.

## Impact

- Code: `media_server/normalization.py` (path zones, the normalization function, subfolder months, `format_fixes`), `media_server/rename_candidates.py` (a single-file capture date lookup for the rename check, the third group in the response), and `media_server/server.py` (the naming policy applied in `rename_media_file` before the filesystem call). `MediaFileService.rename_media_file` in `filesystem.py` stays a plain filesystem operation.
- API: `rename_media_file` refuses renames it accepted before, inside root-level `yyyy` folders. The `get_rename_candidates` response gains `format_fixes`, `format_fixes_truncated` and `format_fixes_total`, and its proposals may differ from earlier ones because of spaces and mojibake. Misplaced entries for event subfolders carry `allowed_months` instead of `expected_folder`.
- Tests: existing renames in tests use paths outside `yyyy/MM` and keep working; the verify drive script's dated rename must use the normalized name.
- Docs: the README section on rename candidates.
- Out of scope, for later: a library-wide audit of already prefixed names against their capture dates, a naming rule for `yyyy/<file>`, an undo of normalization, and repair of other legacy encodings such as DOS code pages.
