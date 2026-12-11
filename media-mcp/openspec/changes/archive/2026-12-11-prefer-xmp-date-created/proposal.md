# Proposal

## Why

Some videos carry a wrong QuickTime `CreateDate`: a conversion replaced it with the conversion date, or the camera wrote local time where UTC is expected. The server then reports the file as misplaced or proposes a name with the wrong date, and the owner cannot correct it without overwriting the camera's metadata. XMP `DateCreated` (`photoshop:DateCreated`, the IPTC property for the creation date, ISO 8601 with a time zone) can be added next to the existing tags, but today the server reads it only after `CreateDate`, so the correction has no effect.

## What Changes

- XMP `DateCreated` moves up in the capture date order: after EXIF `DateTimeOriginal`, Keys `CreationDate` and EXIF `CreateDate`, and before QuickTime `CreateDate`, QuickTime `MediaCreateDate` and H.264 `DateTimeOriginal`.
- A video with both XMP `DateCreated` and QuickTime `CreateDate` therefore gets its capture date from XMP, for proposals, misplaced files and the check in `rename_media_file` alike.
- The README describes the new order and how to add the tag to a video with a wrong date.

The server still only reads metadata; adding the tag stays a manual step outside it.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: the order of embedded tags that the capture date is taken from.

## Impact

- `media_server/normalization.py` (tag priority) and `media_server/exiftool.py` (the tag list, which follows the same order).
- `tests/test_normalization.py`, `tests/test_exiftool.py`, `README.md`.
- No change to tools, their results, the configuration or dependencies.
- Videos that already have an XMP `DateCreated`, for example edited ones, may get another capture date than today.
