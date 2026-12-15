# Design

## Context

`without_matching_date` drops a leading date and time that repeat the capture time, with a tolerance of one second earlier to three seconds later. Windows Phone forms are already handled for `WP_yyyyMMdd_nnn`. See proposal.md for the motivation.

## Goals / Non-Goals

**Goals:**
- `WP_yyyyMMdd_HH_mm_ss_SmartShoot` with a time up to a minute after the capture time keeps only `SmartShoot` and anything after it.

**Non-Goals:**
- Widening the general three-second tolerance.
- Other Windows Phone lens suffixes such as `_Pro`; add them when the library has such files.

## Decisions

**D1. A separate tolerance for Smart Shoot.** The written time is the time the combined photo was saved, after the user picked the shots, so it is later than the capture time by seconds to a minute. The rule accepts from one second before to 60 seconds after. Alternative: widen `_TIME_TOLERANCE` for every form. Rejected: other forms write the capture time itself, and a wider window would hide real differences.

**D2. Keep `SmartShoot`.** The suffix tells the photo was combined from a burst, which the name date does not. Alternative: drop the whole stem. Rejected by the user.

**D3. Exact form.** The pattern needs `WP_`, eight digits, `_`, three `_`-separated two-digit fields and `_SmartShoot`, so `WP_yyyyMMdd_nnn` and `_Pro` names keep their own handling. An invalid time keeps the stem.

## Risks / Trade-offs

- [Two Smart Shoot photos of one capture second in one folder] → The usual `-N` suffix keeps names unique.
- [The save time is lost from the name] → The file's metadata still has the capture time.

## Migration Plan

Rebuild the `media-mcp` container after the change is merged. The next computation of the lists proposes the short names. To roll back, rebuild the previous image.
