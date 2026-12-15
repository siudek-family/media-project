# Design

## Context

`without_matching_date` already keeps only `SmartShoot` of `WP_yyyyMMdd_HH_mm_ss_SmartShoot` saved up to a minute later, and judges other written forms of a day and time as `yyyyMMdd_HHmmss`. See proposal.md for the motivation.

## Goals / Non-Goals

**Goals:**
- `yyyyMMdd_HH_mm_ss_Selfie`, `_Pro` and `_Smart` keep only the mode.
- `yyyyMMdd HH.mm.ss` drops like `yyyyMMdd_HHmmss`.
- `<date>_nnn 1` gets the name of `<date>_nnn` with the next free `-N`.

**Non-Goals:**
- Modes after a `WP_` prefix other than SmartShoot; add them when the library has such files.
- Copy markers in other forms, such as `(1)` or `- kopia`.

## Decisions

**D1. Only the named modes.** The mode must be `Selfie`, `Pro` or `Smart`, not followed by a letter. Any other word keeps the current behaviour, so an unknown suffix is not taken for a mode.

**D2. Two minutes of tolerance.** The library shows the name time up to 92 seconds after the capture time. The window is from one second before to 120 seconds after, as for Smart Shoot but longer. A photo saved later, such as `20141025_12_14_48_Selfie.jpg` captured at 11:10:18, keeps its stem so the difference stays visible.

**D3. The spaced form is one more entry in the other date forms.** It is judged like `yyyy-MM-dd HH.mm.ss` with the same tolerance, and `_` is accepted as well as whitespace, so names already renamed with the long stem become format fixes.

**D4. The copy marker goes only with a date.** The marker is left out only when the stem without it loses a leading date and something else remains. `Wakacje 1.jpg` and `20141026 1.jpg` keep the marker as `_1`. The `-N` suffix comes from the existing search for a free name, so a copy next to its original gets `-1`, and a copy alone gets the plain name.

## Risks / Trade-offs

- [The digit after a space is not a copy but part of the name] → Only after a leading date that is left out, where the rest is a counter or a mode; the `-N` suffix still keeps names unique.
- [Two mode photos of one second] → The usual `-N` suffix.

## Migration Plan

Rebuild the `media-mcp` container after the change is merged. The next computation of the lists proposes the short names. To roll back, rebuild the previous image.
