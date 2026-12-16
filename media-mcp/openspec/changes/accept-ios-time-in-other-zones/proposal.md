# Proposal

## Why

The library folder `2015/08/Grecja` holds more than 100 iPhone photos named `yyyyMMdd_HHmmssfff_iOS.jpg`. The name holds a UTC time, and the iPhone wrote the capture time in Greek summer time (UTC+3, Europe/Athens, [timeanddate](https://timeanddate.com/time/zone/greece)), because the phone switched to the local time zone during the trip. The current rule converts the UTC time only to the configured zone, Europe/Warsaw (UTC+2), so the times differ by an hour and the proposals keep the whole old name: `20150812_134119217_iOS.jpg` captured at 16:41:19 is proposed as `20150812-164119.20150812_134119217_iOS.jpg`. On 2026-12-16 the user decided that the capture time stays the phone's local time and that the UTC name should be left out.

## What Changes

- When a leading `yyyyMMdd_HHmmssfff_iOS` does not match after conversion to the configured zone, it is also judged in every other time zone offset: a whole number of quarter hours from UTC−12:00 to UTC+14:00, except UTC itself. When the UTC time plus such an offset matches the capture time under the existing tolerance, it is left out: `20150812_134119217_iOS.jpg` captured at 2015-08-12 16:41:19 becomes `20150812-164119.jpg`.
- A name whose time equals the capture time (offset zero) still keeps its stem, as `convert-ios-utc-leading-time` specifies for a name written in local time by another tool.
- The capture time and the file metadata are not changed.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: a leading iOS UTC date and time is also left out when it matches in another time zone.

## Impact

- `media_server/normalization.py`: the UTC form in `without_matching_date`.
- `README.md` and the `get_rename_candidates` description.
- `tests/test_normalization.py`.
- No change to the MCP tool signatures, configuration keys or the index.
