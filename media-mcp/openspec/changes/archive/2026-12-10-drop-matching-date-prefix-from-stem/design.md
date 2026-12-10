# Design

## Context

`normalization.normalized_name(name, moment, taken)` builds every normalized name: for rename proposals (`build_lists`), for format fixes (`format_fix`, with the prefix date as `moment`) and for the name `rename_media_file` requires (`required_name`). It drops the stem only when it equals `f"{moment:%Y%m%d_%H%M%S}"` and the name has an extension. See proposal.md for the motivation and the spec delta for the exact behavior.

## Goals / Non-Goals

**Goals:**
- Proposals, format fixes and the rename check keep agreeing, because one function decides.
- Applying the rule to its own result changes nothing, so a renamed file does not come back as a format fix. The one exception is a stem kept because of a space (D7).

**Non-Goals:**
- Dates elsewhere in the stem (`IMG_20261202_230315`) or written differently (`2006-10-20_DSCN1111`).
- Partial times (`HH`, `HHmm`) and times with separators inside (`20061020_20_11_54`): the digits are kept.
- Ranges written with `_` only (`20061020_20061022_Wycieczka`): the first day is dropped.
- A tolerance between the time in the name and the capture time.

## Decisions

**D1. A pure helper, called from `normalized_name`.** A new function takes the repaired, trimmed stem and `moment` and returns the stem without the matching leading date, possibly empty. `normalized_name` calls it after mojibake repair and before whitespace becomes `_`, so a space can be told from an `_` (D7). It replaces the current equality check. Alternative: stripping in `build_lists`; rejected because format fixes and `rename_media_file` would then disagree with the proposals.

**D2. Order of checks in one step.** The stem must start with the day followed by a run of `_` and `-` or the end, with no whitespace next to the run; the separators after a time follow the same rule; otherwise it is returned as it is. Then the first matching line decides:

| Digits after the separators | Result |
|---|---|
| 6 digits equal to `HHmmss`, then a separator or the end | drop day and time |
| any other 6 digits | keep the stem |
| after separators with a `-`: digits other than the same day | keep the stem (day range) |
| anything else, or no digits | drop the day |

**D3. Repeat until nothing changes.** After a drop the step runs again on the rest. Without this, `20061020_20061020_X` would become a name that is itself a format fix.

**D4. Exactly 6 digits are read as a time, shorter numbers are not.** A differing time keeps the whole stem, so that a clock difference stays visible next to the full original name; so does a time that does not end at a separator, such as `20061020_201154(0)`. A shorter number may be a counter that happens to equal the hour (`20061020_20.jpg` taken after 20:00), and dropping it could not be undone, so it always stays. Alternative: dropping a matching `HH` or `HHmm`; tried and withdrawn for that reason.

**D5. Nothing left.** With an extension the name is `{prefix}[-N]{ext}`, as today. Without one the original normalized stem is used, since a bare prefix is not a prefixed name and would become a candidate again.

**D6. `NameRule` does not change.** `required_name` splits the expected name at the first dot after the prefix, which works for a shortened stem as well.

**D7. A space is not a separator, but the `_` written for it is.** `20061020 Wakacje.jpg` keeps its stem and becomes `20061020-201154.20061020_Wakacje.jpg`. In that name the `_` cannot be told from an original one, so it is listed as a format fix to `20061020-201154.Wakacje.jpg`. Alternative: never dropping a lone day from a prefixed name, which would be stable but would leave `20061020-201154.20061020_DSCN1111.mov` as it is. The user chose to keep the format fix. One exception: a stem that is only the day, whitespace and the full time (`20061020 201154.jpg`) is dropped at once, as it was before this change, instead of after a second rename.

## Risks / Trade-offs

- [A file with a space after the day is renamed twice] → Accepted (D7). Each step is listed and reviewed before it is applied.
- [Two files that differ only in the dropped part get the same name] → The existing `-N` suffix keeps them apart.
- [Files already renamed with a repeated day appear as format fixes] → Intended; `format_fixes_total` shows how many there are.
