# Design

## Context

`without_matching_date` already drops a matching leading day and keeps what follows it, so `20061020_001` becomes `001`. Other forms (Dropbox, `IMG_`, `data-`, iOS UTC) are rewritten to the compact form and judged by the same rules, keeping the stem as written when nothing is left out. See proposal.md for the motivation.

## Goals / Non-Goals

**Goals:**
- `WP_yyyyMMdd_nnn` with a matching day keeps only `nnn` and anything after it.

**Non-Goals:**
- The Windows 10 Mobile form `WP_yyyyMMdd_HH_mm_ss_Pro`; add it when the library has such files.
- Lower-case `wp_`.

## Decisions

**D1. Strip the marker, then judge as a leading day.** `WP_` is removed and the rest is judged by the existing leading-day rules. When nothing is left out, the stem is kept as written, `WP_` included. Alternative: keep `WP_` before the counter (`WP_001`). Rejected by the user in favour of the counter alone, as for a bare `20061020_001`.

**D2. Exactly three counter digits.** The pattern needs `_` and three digits not followed by a fourth, so `WP_yyyyMMdd_HH_mm_ss_Pro` (two digits) and longer numbers keep their stems instead of losing part of a time.

## Risks / Trade-offs

- [Two photos of one second with the same counter in one folder] → The usual `-N` suffix keeps names unique.
- [The `WP_` marker is lost from the name] → The camera model stays in the photo's metadata.

## Migration Plan

Rebuild the `media-mcp` container after the change is merged. The next computation of the lists proposes the short names. To roll back, rebuild the previous image.
