# Design

## Context

`without_matching_date` reads a leading `yyyyMMdd_HHmmssfff_iOS` as UTC, converts it to the configured zone and judges it like `yyyyMMdd_HHmmss`, with the tolerance of one second before to three seconds after the capture time (`convert-ios-utc-leading-time`). Capture dates are the camera's wall-clock time, which a phone sets to the zone it is in. See proposal.md for the motivation.

## Goals / Non-Goals

**Goals:**
- Leave out an iOS UTC time that repeats the capture time in the time zone the phone was in.
- Keep every proposal that the configured zone already gives.

**Non-Goals:**
- Changing capture times or converting them to the configured zone.
- Other name forms that carry a time in another zone, such as `yyyyMMdd-HHmm`; add them when needed.

## Decisions

**D1. Any real offset after the configured zone.** The configured zone is tried first, unchanged. When it does not leave the date out, the offset between the UTC time and the capture time is computed for each tolerance step; when one of them is a whole number of quarter hours from −12:00 to +14:00, the UTC time plus that offset is rewritten as `yyyyMMdd_HHmmss` and judged as before. Quarter hours cover the zones with :30 and :45 offsets. This revises `convert-ios-utc-leading-time` D1, which rejected whole-hour offsets because they would also hide a clock set an hour wrong: the user accepts that risk, since photos from trips follow the phone's local time. Alternative: a list of named zones. Rejected: the offset is what the name and the capture time show, and a list would miss trips.

**D2. Not offset zero.** A name whose UTC time equals the capture time is kept, as before. With the configured zone it would be a local time written by another tool, which `convert-ios-utc-leading-time` keeps visible; when the configured zone is UTC, the first step already leaves it out.

## Risks / Trade-offs

- [A camera clock set a whole number of hours wrong is no longer visible in the name] → Accepted by the user; the capture time is unchanged, so the difference shows only against other devices.
- [Two photos in one second] → The existing `-N` suffix keeps both names unique.

## Migration Plan

Rebuild the `media-mcp` container after the change is merged. The next computation of the lists proposes the short names. To roll back, rebuild the previous image.
