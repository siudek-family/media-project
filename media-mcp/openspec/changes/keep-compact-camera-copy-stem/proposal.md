# Proposal

## Why

Some Android cameras name photos `IMGyyyyMMddHHmmss.jpg`, without the `_` that `IMG_yyyyMMdd_HHmmss` has. The server keeps such a stem, so the original becomes `20250329-210112.IMG20250329210112.jpg`. A second copy added by a file manager, `IMG20250329210112 1.jpg`, is proposed as `20250329-210112.IMG20250329210112_1.jpg`, with the copy marker turned into part of the stem and no `-N` suffix next to the original. The library holds three such copies (2025/03). Their capture time matches the time in the name.

## What Changes

- A stem `IMG` or `VID`, a day and time `yyyyMMddHHmmss` and a copy marker (a number of one or two digits without a leading zero after whitespace, or in parentheses) keeps the stem without the marker when the day and time are from ten seconds before the capture time to three seconds after it. The copy gets the original's name with the next free `-N` suffix, and the original is renamed first.
- A time outside the window, another day, a counter with a leading zero, extra digits after the time and other prefixes are judged as before.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: the copy marker after a matching compact camera name is left out of the stem.

## Impact

- `media_server/normalization.py`: a new check in `normalized_name`, and the file is sorted as a marked copy.
- `README.md`.
