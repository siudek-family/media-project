# Proposal

## Why

A call recorder names an `.m4a` recording after its local start with the day, a space and the time written `HH-mm-ss`: `2025-11-30 22-03-40 (phone) Jan Kowalski (123 456 789) ↙.m4a`. The server reads only `yyyy-MM-dd-HHmmss` as the start of a voice recording, so two such files of 2025/11 were proposed with the end of the call, `20251130-220524`, and the date repeated in the stem. The tags confirm the name: QuickTime `CreateDate` minus `Duration` is 22:03:40 and 22:06:51, the same second as in the names. The user chose to read this form as the start of the recording.

## What Changes

- An `.m4a` recording named `yyyy-MM-dd HH-mm-ss` (whitespace after the day) is judged like one named `yyyy-MM-dd-HHmmss`: the start in the name is the capture time when the QuickTime end minus the length is within six seconds of it, or the QuickTime date is from a minute before it to three seconds after it.
- A leading `yyyy-MM-dd HH-mm-ss` is judged as `yyyyMMdd_HHmmss` when the stem is shortened, so only the rest of the stem is kept: `2025-11-30 22-03-40 (phone) Jan Kowalski (123 456 789) ↙.m4a` becomes `20251130-220340.(phone)_Jan_Kowalski_(123_456_789)_↙.m4a`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: voice recordings named `yyyy-MM-dd HH-mm-ss` take their start from the name.

## Impact

- `media_server/normalization.py`: `_RECORDER_START`, `_recording_start` and `_OTHER_DATE_FORMS`.
- `README.md` and the `get_rename_candidates` description.
- Already prefixed names give no new format fixes: `find_format_fixes` over the 64,785 paths of the library finds none.
