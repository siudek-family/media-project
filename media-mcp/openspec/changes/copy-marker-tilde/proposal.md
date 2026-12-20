# Proposal

## Why

The Google Photos editor names an edited copy of a photo by the original name with `~2` after it: `2020/01/20200122_171706~2.jpg` is an edited copy of `20200122-171706.jpg`, captured at the same second. Such a stem is proposed whole after the capture time, `20200122-171706.20200122_171706~2.jpg`, so the day and time appear twice. A copy marker after a matching full time (` 1`, ` (2)`, `_1`) is already left out whole, but `~` is not one of its separators. The library holds 4 such files from 2020 and 2022, two next to their originals and two cropped copies that are the only version, and the user decided that they get `-N` names like other copies. The same rule also applies to 7 more `~2` copies from 2024 to 2026 and to one already prefixed copy in 2019/03.

## What Changes

- A copy marker after a stem of only a matching `yyyyMMdd_HHmmss` may also be `~` followed by a number of one or two digits without a leading zero. The file gets the capture time alone, or the next free `-N` suffix next to the original.
- A leading zero (`~02`), letters after the number, and a time outside the window are judged as before.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: `~` joins the separators of a copy marker after a matching full time.

## Impact

- `media_server/normalization.py`: one more alternative in `_FULL_TIME_COPY`.
- `README.md` and the `get_rename_candidates` description.
- The requirement this change modifies is added by `drop-copy-marker-after-full-time`, so that change must be archived first.
