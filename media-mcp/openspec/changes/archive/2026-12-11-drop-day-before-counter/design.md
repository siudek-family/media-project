# Design

## Context

Every normalized name is built by `normalized_name`, which calls `without_matching_date(stem, moment)`. Proposals (`build_lists`), format fixes (`format_fix`, with the prefix date as `moment`) and the name `rename_media_file` requires (`required_name`) all go through it. `without_matching_date` matches the stem with `_LEADING_DAY` (eight digits, a run of `_`/`-`, more digits, the rest). It continues only when the eight digits equal `moment` as `yyyyMMdd`, and it returns the stem as it is when no separator follows the day. See proposal.md for the motivation and the spec delta for the behavior.

## Goals / Non-Goals

**Goals:**
- Proposals, format fixes and the rename check keep agreeing, because the one helper decides.
- Applying the rule to its own result changes nothing, so a renamed file does not come back as a format fix.

**Non-Goals:**
- Other day spellings (`yyyy-MM-dd`, `dd.MM.yyyy`, `MMddyyyy`).
- Counters in other brackets (`[002]`) or after a separator (`20080805_(002)`). These keep their stem.
- Choosing between `yyyyMMdd` and `ddMMyyyy` when a stem could be read both ways. The helper compares the digits with the capture day, so no guessing is needed.

## Decisions

**D1. Accept either spelling of the day in the existing loop.** The loop's day check compares the eight digits with both `f"{moment:%Y%m%d}"` and `f"{moment:%d%m%Y}"`. The range check (`-` separator followed by another eight-digit day) treats either spelling of the same day as "the same day". Every other rule (separators, whitespace, a following `HHmmss`, repetition) applies unchanged. Alternative: a second pass for `ddMMyyyy` only. It was rejected because the two passes could disagree on stems such as `20080805_04082008_X`.

**D2. A counter in parentheses directly after the day.** Before the existing "no separator after the day keeps the stem" check, the helper tests whether there are no separators and no digits and the rest starts with `(` + one or more digits + `)`. If so, the stem becomes those digits followed by whatever comes after `)`, and the loop continues, as for a dropped day. Any other rest without a separator still returns the stem unchanged, so `20061020DSCN1111` and `20080805(kopia)` are kept. Keeping the digits without parentheses gives `20080805-181558.002.jpg`, the same shape as the existing `20061020_201154_001.jpg` becoming `20061020-201154.001.jpg`. Alternatives:
- Dropping the counter entirely. The capture time already tells most files apart, but dropping information cannot be undone, and two burst shots in the same second would then differ only by `-N`.
- Keeping `(002)` with its parentheses. It is longer and inconsistent with `_001`.

**D3. Stability.** After D2 the stem starts with the counter digits, which are never eight digits followed by the cases above in real names. Even if they were, the day check would have to match the capture day again. Applying the rule to `20080805-181558.002.jpg` therefore leaves it unchanged, and it is not a format fix. A test covers this for every new example.

**D4. No change to `normalized_name`, `NameRule` or the list code.** They already call the helper, and `required_name` splits the expected name at the first dot after the prefix.

## Risks / Trade-offs

- [A `ddMMyyyy` number that is not a date happens to equal the capture day] → Accepted. The number must equal the exact capture day, which is strong evidence that it is the date.
- [Two files with the same capture second and different counters] → The counter stays in the name (D2), so they keep different names; the existing `-N` suffix covers anything left.
- [Files already renamed with a day before a counter appear as format fixes] → Intended; they are listed for review like any other format fix.

## Migration Plan

Rebuild the `media-mcp` container after the change is merged. The next computation of the lists proposes the short names for `2008/08`; no data migration is needed. To roll back, rebuild the previous image. Names already applied stay valid, because a prefixed name whose stem does not start with the day is never a format fix under either rule.
