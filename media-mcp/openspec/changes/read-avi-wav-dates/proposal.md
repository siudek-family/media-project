# Proposal

## Why

About 500 camera videos and sound recordings in month and event folders record when they were made, but in tags the server does not read, so they get no date-based names. Nikon cameras write the date of an `.AVI` in their own tags, and other `.AVI` and `.WAV` files use RIFF tags.

## What Changes

- Three further fallbacks for the capture date, after the existing tags: Nikon `DateTimeOriginal`, RIFF `DateTimeOriginal`, and RIFF `DateCreated` together with `TimeCreated`.
- All three are local wall-clock time and are used as written.
- Files that have any of the earlier tags are dated exactly as before.

## Capabilities

### New Capabilities

### Modified Capabilities

- `media-filename-normalization`: the ordered list of capture-date tags gains three fallbacks

## Impact

`media_server/exiftool.py` (tags read), `media_server/normalization.py` (priority and the date/time pair), tests and the README. Files that now have a date become rename candidates or are reported as misplaced, and a rename to their normalized name is accepted.
