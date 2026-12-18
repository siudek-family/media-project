# Design

## Context

`without_matching_date` keeps only the mode of `yyyyMMdd_HH_mm_ss_Selfie`, `_Pro` and `_Smart` saved up to two minutes later, and only `SmartShoot` of `WP_yyyyMMdd_HH_mm_ss_SmartShoot`. The design of `recognize-lumia-modes-and-copies` left modes after `WP_` out until the library had such files; it now has 190. See proposal.md for the motivation.

## Goals / Non-Goals

**Goals:**
- `WP_yyyyMMdd_HH_mm_ss_Pro`, `_Selfie` and `_Smart` keep only the mode, and a copy next to the photo without the prefix gets the next `-N` suffix.

- A name time up to three seconds before the capture time also keeps only the mode.
- `<date>_nnn (2)` gets the name of `<date>_nnn`, with the next free `-N` only when that name is taken.

**Non-Goals:**
- Telling which of the two files is the original.

## Decisions

**D1. An optional prefix on the same pattern.** The camera mode pattern accepts an optional `WP_` in front, so the window, the named modes and the rest of the stem behave as without the prefix. Alternative: a separate pattern like Smart Shoot; it would repeat the same rule.

**D2. The suffix comes from the search for a free name.** Both files get the same stem, so the one renamed second gets `-1`. Which file that is depends on the order of renaming; both are kept.

**D3. Earlier scenarios change.** The scenario of `recognize-windows-phone-day` in which `WP_20130319_09_36_16_Pro.jpg` keeps its stem, and the matching test cases for the Windows Phone day and Smart Shoot rules, now expect `20130319-093616.Pro.jpg` and `20130727-165947.Pro.jpg`. A time after `WP_` is still not taken for a counter.

**D4. Three seconds before.** The library shows Pro mode names up to three seconds before the capture time (four files in 2016). The window starts at -3 s instead of -1 s; the Smart Shoot window stays as it is.

**D5. ` (N)` is a copy marker.** The copy marker pattern accepts whitespace and digits in parentheses as well as whitespace and digits. As before, it goes only with a leading date that is left out, so `Wakacje (2).jpg` keeps `_(2)`, and other words in parentheses, such as ` (kopia)`, stay. The four files already renamed with `_(2)` have no leading date and do not change.

## Risks / Trade-offs

- [The `WP_` file is the one the user edited (Lightroom rating) and gets the suffix] → Both files are kept under readable names; the suffix only tells them apart.

## Migration Plan

Rebuild the `media-mcp` container after the change is merged. The next computation of the lists proposes the short names. To roll back, rebuild the previous image.
