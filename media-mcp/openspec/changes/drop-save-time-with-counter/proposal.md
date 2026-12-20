# Proposal

## Why

The Mi Note 10 Pro gallery names a photo it saves again by the save time with `_01` after it: `2020/09/20200905_100800_01.jpg` was captured at 10:07:34, 26 seconds before the time in its name. Such a stem is proposed whole after the capture time, `20200905-100734.20200905_100800_01.jpg`, so the name repeats the day. A stem of only a later save time is already left out, but the counter keeps this rule from applying. The library holds 6 such files from 2020 and 2021, each saved 4 to 63 seconds after the capture and each the only version of its photo, and the user decided that they get plain names.

## What Changes

- A stem of only `yyyyMMdd_HHmmss` followed by `_` and a counter from `01` to `09` is left out whole when its time is more than three seconds and at most two minutes later than the capture time. The file gets the capture time alone, or the next free `-N` suffix next to the original.
- A time that still repeats the capture time (`20200924_103156_01.jpg` at 10:31:54 keeps `.01`), a time more than two minutes later or earlier, a counter of `10` or more, three digits or more text are judged as before.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: a later save time with a counter after it is left out.

## Impact

- `media_server/normalization.py`: one more check in `normalized_name`.
- `README.md` and the `get_rename_candidates` description.
