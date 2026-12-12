# Design

## Context

Every normalized name goes through `without_matching_date(stem, moment)` in `media_server/normalization.py`. Proposals, format fixes (with the prefix date as `moment`) and the name `rename_media_file` requires all call it, so they agree. The helper reads the stem with `_LEADING_DAY` (eight digits, a run of `_`/`-`, digits, the rest) in a loop that continues while the day matches `moment` as `yyyyMMdd` or `ddMMyyyy`. A counter in parentheses right after the day (`_COUNTER`) is the only case where no separator follows a dropped day. See proposal.md for the motivation and the spec delta for the behavior.

## Goals / Non-Goals

**Goals:**
- Proposals, format fixes and the rename check keep agreeing, because the one helper decides.
- Applying the rule to its own result changes nothing.
- A stem that is kept is kept exactly as written; it is not rewritten into the compact form.

**Non-Goals:**
- A tolerance on the time: the dashed time must equal the capture time to the second, like a compact `HHmmss`.
- Other dashed forms: a dashed date without a time (`2010-08-28`), `HH-mm-ss` or `HH:mm:ss`, or a `-N` suffix that Dropbox adds after the time.
- A dot counter followed by more text (`20100826.2_kopia`).

## Decisions

**D1. Translate the dashed date and time, then reuse the existing rules.** At the start of the helper, a new pattern matches `yyyy-MM-dd`, one run of whitespace or `_`, `HH.mm.ss` and the rest. When it matches, the helper runs on `yyyyMMdd_HHmmss` + rest. If that returns the translated stem unchanged, the helper returns the original stem instead; otherwise it returns the shortened result. This keeps one set of rules for separators, a following time, whitespace after the time and repetition. The two cases the spec names fall out of them: a time that differs keeps the stem, and the whole stem being the date and time gives an empty result. Alternatives:
- A separate branch with its own rules for the dashed form. It would duplicate the separator and whitespace rules and could drift from them.
- Rewriting the dashed form even when the stem is kept. It would change the kept stem (`2010-08-27_17.19.26` → `20100827_171926`), hiding what the original name said.

The whitespace between the date and the time is matched before whitespace becomes `_`, and `_` is also accepted, so a file already renamed to `…2010-08-28_17.59.38.jpg` is a format fix.

**D2. A dot counter is a counter.** In the loop, next to the `_COUNTER` check, a stem whose day is followed directly by `.` and digits that end the stem becomes those digits. Requiring the digits to end the stem keeps `20061020.DSCN1111` and `20100826.2_kopia` as they are, so the existing scenario "No separator after the day" still holds. Alternative: treat `.N` exactly like `(N)`, allowing text after it. It was rejected because `.` is also how a camera name could follow a date, and there are no such names with text in the library to justify it.

**D3. Exact time match.** The one-second difference in `2010-08-27 17.19.26.jpg` (EXIF 17:19:25) is kept visible, as the existing "Full time that differs" rule does for compact times. Alternative: a ±1 s tolerance for the dashed form only. It was rejected because the two forms would then disagree, and the stem then shows the difference instead of hiding it.

**D4. Stability.** The results `20100828-175938.jpg` and `20100826-183504.2.jpg` have stems that are empty or a short number, which neither pattern matches, so they are not format fixes. Tests cover this.

## Risks / Trade-offs

- [The 27.08 file keeps a long name] → Intended (D3). The user can still rename it by hand outside the dated zone or accept the long name.
- [A dashed stem that is not a capture date happens to match the capture second] → Accepted; matching to the second is strong evidence that it is the date.

## Migration Plan

Rebuild the `media-mcp` container after the change is merged. The next computation of the lists proposes the short names for the files in `2010/08`; no data migration is needed. To roll back, rebuild the previous image.
