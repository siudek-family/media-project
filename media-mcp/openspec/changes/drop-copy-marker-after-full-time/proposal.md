# Proposal

## Why

A copy of a phone photo named only by its day and full time keeps the copy marker as a stem: `20210818_145545 1.jpg`, a near-identical copy of `20210818_145545.jpg` captured at 14:55:50, is proposed as `20210818-145550.1.jpg`. Samsung phones name a second photo taken in the same second with `_1` after the time (`20211010_154130_1.jpg`), which is proposed the same way. The `.1` stem looks like a counter, while the library marks a second file with the same time by the `-N` suffix. The library holds 11 such files from 2021 and 2022, and the user decided that they get `-N` names.

## What Changes

- A stem of only `yyyyMMdd_HHmmss` that repeats the capture time, followed by a copy marker, is left out whole. A copy marker here is a number of one or two digits without a leading zero after whitespace, in parentheses after whitespace, or after `_`. The file gets the capture time alone, or the next free `-N` suffix next to the original.
- A counter with a leading zero or of three digits (`20061020_201154 001.jpg`, `20200101_120000_123.jpg`), a time outside the window, a later save time, a lone day and a stem with more text are judged as before.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: a copy marker after a matching full time is left out with it.

## Impact

- `media_server/normalization.py`: one more check in `normalized_name`.
- `README.md` and the `get_rename_candidates` description.
- Names already renamed with a `.1` stem stay as they are: a stem of only digits is not a format fix.
