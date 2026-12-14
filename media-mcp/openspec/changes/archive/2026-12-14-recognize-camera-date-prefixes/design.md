# Design

## Context

`without_matching_date` translates a leading `yyyy-MM-dd HH.mm.ss` into `yyyyMMdd_HHmmss`, judges that, and returns the stem as written when nothing is left out. See proposal.md for the motivation.

## Goals / Non-Goals

**Goals:**
- One way to judge every other form of a leading date and time, so proposals, format fixes and the rename check keep agreeing.

**Non-Goals:**
- Other camera words (`PXL_`, `DSC_`, `Screenshot_`). Add them when the library has such files.
- A day without a time after `IMG_`, `VID_` or `data-`.

## Decisions

**D1. A list of other forms.** Each form is a pattern with groups for year, month, day, hour, minute, second and the rest of the stem. The first form that matches the whole stem is rewritten as `yyyyMMdd_HHmmss` plus the rest, with each field after the year padded to two digits, and judged under the existing rules. When the judged stem equals the rewritten one, the original stem is returned. Alternative: strip `IMG_` and recurse. Rejected because a day alone after `IMG_` would then be left out, and the camera word with it.

**D2. The seconds end the number.** Each pattern requires a non-digit or the end of the stem after the seconds. Otherwise `data-2011-11-6-17-50-588` would be read with seconds `58` and a rest of `8`; the compact form would have seven digits after the day, which the day rule treats as a counter, leaving out only the day. The Dropbox form gets the same check, which fixes the same flaw there.

**D3. The camera word goes with a matching date.** `IMG_`, `VID_` and `data-` only say where the name came from. Once the date is in the prefix they carry nothing, so they are left out with it, as the user asked (2026-12-14).

## Risks / Trade-offs

- [A file named `IMG_` with a matching date but a different origin] → Accepted; the word has no meaning beyond the date.
- [Spec delta modifies requirements also modified by `tolerate-one-second-in-leading-time`, which is not archived yet] → Archive `recognize-more-date-prefixes`, then `tolerate-one-second-in-leading-time`, before this change.

## Migration Plan

Rebuild the `media-mcp` container after the change is merged. The next computation of the lists proposes the short names, and lists files already renamed with the long names as format fixes. To roll back, rebuild the previous image.
