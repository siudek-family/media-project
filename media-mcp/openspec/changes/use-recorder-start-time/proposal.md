# Proposal

## Why

The iPhone voice recorder export names a recording after its local start, `2018-09-08-120331.m4a`, and writes into QuickTime `CreateDate`, in UTC, either the end of the recording or a time up to about a minute before the start. Of six files in 2018/09, two have the end (12:03:31 plus 5:17 gives 12:08:48) and four have a time 4 to 36 seconds before the name. The server took that date, so `2018-09-08-120331.m4a` would become `20180908-120848.2018-09-08-120331.m4a`: the time is the end of the recording and the name repeats the date. The user chose to take the start time from the name when the tags confirm it.

## What Changes

- When the capture date comes from a QuickTime date converted from UTC, and an `.m4a` file name starts with `yyyy-MM-dd-HHmmss`, the time in the name is the capture time when that date minus `Duration` is within three seconds of it, reported as `QuickTime:CreateDate - QuickTime:Duration`, or when that date is from 60 seconds before it to three seconds after it, reported as `file name near QuickTime:CreateDate`.
- A leading `yyyy-MM-dd-HHmmss` is judged like `yyyyMMdd_HHmmss`, so it is left out when it repeats the capture time: the recording becomes `20180908-120331.m4a`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: voice recordings take their capture time from the start written in their name when QuickTime `CreateDate` confirms it, and a leading `yyyy-MM-dd-HHmmss` repeats the date like `yyyyMMdd_HHmmss`.

## Impact

- `media_server/normalization.py`: `capture_date` and the leading date forms.
- `README.md` and the `get_rename_candidates` description.
- Files of other types named `yyyy-MM-dd-HHmmss` keep their capture date; their leading date is left out only when it repeats it.
