# Design

## Context

`without_matching_date(stem, moment)` in `media_server/normalization.py` decides, for proposals, format fixes and the name `rename_media_file` requires, which leading date is left out. It compares the six digits after a matching day with `moment` as `HHmmss`, exactly. The dashed form is translated to `yyyyMMdd_HHmmss` and goes through the same comparison. See proposal.md for the motivation.

## Goals / Non-Goals

**Goals:**
- One tolerance for both forms, decided in one place.
- Proposals, format fixes and the rename check keep agreeing.
- Applying the rule to its own result changes nothing.

**Non-Goals:**
- A tolerance on a day without a time, or on time zone offsets (`20100320_105157000_iOS.jpg`, one hour off, is kept as it is).
- Changing the space rule (D7 of `drop-matching-date-prefix-from-stem`).

## Decisions

**D1. A set of matching day-and-time pairs.** The helper builds the pairs `(day, HHmmss)` for `moment - 1 s`, `moment` and `moment + 1 s`, each day written as `yyyyMMdd` and `ddMMyyyy`. A day followed by six digits is left out when that pair is in the set. This replaces D3 of `recognize-more-date-prefixes`, at the user's request (2026-12-14): every dashed name in the library seen so far is one second later than the capture time. Alternatives:
- `+1 s` for the dashed form only. Rejected by the user in favour of one rule for both forms.
- A larger tolerance. No data needs it, and a wider window would hide real differences.

**D2. A neighbouring day only with its time.** A leading day that is not the day of `moment` is accepted only when separators and a time from the set follow it. So `20061021_000000_x` captured at 2006-10-20 23:59:59 loses its date, while `20061021_x` keeps it. The checks for what follows the time are those of the existing six-digit branch.

**D3. Examples of a differing time move to two seconds.** Spec scenarios and tests that used a one-second difference to show a kept stem now use two seconds, so they still show the same rule.

## Risks / Trade-offs

- [A stem whose time is one second off but means something else] → Accepted; a name that agrees with the capture date to within a second repeats it.
- [Spec delta modifies a requirement added by `recognize-more-date-prefixes`, which is not archived yet] → Archive `recognize-more-date-prefixes` before this change.

## Migration Plan

Rebuild the `media-mcp` container after the change is merged. The next computation of the lists proposes the short names; no data migration is needed. To roll back, rebuild the previous image.
