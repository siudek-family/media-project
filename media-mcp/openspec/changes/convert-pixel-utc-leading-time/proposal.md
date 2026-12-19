# Proposal

## Why

The Google Pixel 2 names photos with the UTC time and milliseconds, `yyyyMMdd_HHmmssfff`, sometimes with a mode after a dot: `2021/01/20210113_090544479.jpg` was captured at 10:05:44 (`OffsetTimeOriginal` `+01:00`) and `2020/12/20201204_190319447.NIGHT.jpg` at 20:03:19. Only the day is read as a date, so the names would become `20210113-100544.090544479.jpg` and `20201204-200319.190319447.NIGHT.jpg`, which repeat the time in UTC. The library holds 32 such names. The user chose to convert them like the `_iOS` names.

## What Changes

- A leading `yyyyMMdd_HHmmssfff` with no digit after it is converted from UTC to the configured time zone and left out when it then matches the capture time, within the window of a leading full time.
- A mode after a dot that follows it, such as `.NIGHT`, is kept without the dot.
- Unlike `_iOS` names, it is not judged at other offsets, since nothing in the name says it is a UTC time; a name that does not match is judged as before.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: a Pixel UTC time at the start of a stem is left out when it matches.

## Impact

- `media_server/normalization.py`, `README.md` and the `get_rename_candidates` description.
- The milliseconds leave the name.
