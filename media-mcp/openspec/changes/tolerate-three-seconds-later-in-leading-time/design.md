# Design

## Context

`without_matching_date(stem, moment)` in `media_server/normalization.py` builds a set of matching `(day, HHmmss)` pairs from `moment` shifted by each offset in `_TIME_TOLERANCE`, today `(-1, 0, 1)`, with each day written as `yyyyMMdd` and `ddMMyyyy`. Every other form (`yyyy-MM-dd HH.mm.ss`, `IMG_`, `VID_`, `data-`) is translated to `yyyyMMdd_HHmmss` first, so this set alone decides the tolerance for proposals, format fixes and the name `rename_media_file` requires. See proposal.md for the motivation.

## Goals / Non-Goals

**Goals:**
- One window for every form, decided in one place.
- Proposals, format fixes and the rename check keep agreeing, and applying the rule to its own result changes nothing.

**Non-Goals:**
- A tolerance on a day without a time, or on time zone offsets.
- A separate window for each form.

## Decisions

**D1. A window from one second before to three seconds after.** `_TIME_TOLERANCE` becomes the offsets −1 through +3. This replaces D1 of `tolerate-one-second-in-leading-time`, at the user's request (2026-12-14): a time in a name, when it differs, is later than the capture time by up to three seconds. The one earlier case in the library, `data-2011-11-6-17-50-58.3gp` captured at 17:50:59, keeps −1 in the window. Alternatives:
- `0..+3`. Rejected because that recorder file, already covered by the spec, would keep its date in the stem.
- `-3..+3`. Rejected: nothing in the library is two or more seconds earlier, and a wider window hides real differences.
- `-1` for `data-` only and `0..+3` for the other forms. Rejected in favour of one rule for every form, as in the earlier change.

**D2. The neighbouring-day rule is unchanged.** A day that is not the day of `moment` still counts only with a time from the set, so the next day may now come with a time up to three seconds later, and the previous day only with one second earlier.

**D3. Examples of a differing time move outside the window.** Spec scenarios and tests that showed a kept stem with a time two seconds off (`201156`, `000001` across midnight, `IMG_…_230042`, `17.19.27`) now use four seconds later or two seconds earlier, so they still show the edge of the rule.

## Risks / Trade-offs

- [A name whose time is two or three seconds later than the capture time but stands for another shot, such as a burst] → Accepted; such a name agrees with the capture time closely enough to repeat it, and each file keeps its own capture time in the prefix.
- [Names given before this change keep a long stem] → They become format fixes with the short name; no manual step is needed.

## Migration Plan

Rebuild the `media-mcp` container after the change is merged. The next computation of the lists proposes the short names; no data migration is needed. To roll back, rebuild the previous image.
