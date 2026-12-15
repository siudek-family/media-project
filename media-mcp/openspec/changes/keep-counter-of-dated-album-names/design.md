# Design

## Context

`without_matching_date` drops leading dates that repeat the capture time, and keeps only the counter of `WP_yyyyMMdd_nnn`. Album exports put the counter first and the album days after it. See proposal.md for the motivation.

## Goals / Non-Goals

**Goals:**
- `nnn_d-d.M.yyyy_title` and `nnn_d.M.yyyy_title` keep only `nnn` when the capture day is in the written days.

**Non-Goals:**
- Ranges across months, such as `30.07-02.08.2014`; add them when the library has such files.
- Dates in other positions of the stem.

## Decisions

**D1. The title is left out.** The title repeats what the event folder names. Alternative: keep it (`001_Kazimierz`). Rejected by the user.

**D2. The whole stem must have the form.** The pattern needs digits, `_`, one or two digits for the day, an optional `-` and end day, `.`, one or two digits for the month, `.`, four digits for the year, and either the end of the stem or `_` and anything. A title glued to the year, or a stem that starts with the title, keeps the stem.

**D3. The capture day must be in the range.** The range is inclusive. A day outside it, or an impossible date, keeps the stem, so a wrong camera clock stays visible.

## Risks / Trade-offs

- [A title that says more than the folder name] → Lost from the name; the user accepted this for album exports.
- [Two photos with one counter and one second in a folder] → The usual `-N` suffix keeps names unique.

## Migration Plan

Rebuild the `media-mcp` container after the change is merged. The next computation of the lists proposes the short names. To roll back, rebuild the previous image.
