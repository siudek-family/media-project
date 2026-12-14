# Design

## Context

`without_matching_date` judges other forms of a leading date by rewriting them as `yyyyMMdd_HHmmss` and keeping the stem as written when nothing is left out. All of them are local times. Capture dates are local wall-clock times in the configured `timezone`, which until now only `capture_date` used. See proposal.md for the motivation.

## Goals / Non-Goals

**Goals:**
- Leave out an iOS UTC time that repeats the capture time, in winter and in summer.
- Proposals, format fixes and the rename check keep agreeing.

**Non-Goals:**
- Other UTC name forms; add them when the library has them.
- A tolerance of whole hours, which would hide real differences.

## Decisions

**D1. Convert, then judge as before.** The UTC form `yyyyMMdd_HHmmssfff_iOS` is parsed as UTC, converted to the zone and rewritten as `yyyyMMdd_HHmmss` plus the rest of the stem, then judged by the existing rules. The milliseconds are ignored. An impossible date keeps the stem. Alternative: accept any whole-hour offset. Rejected: it would also hide a clock set an hour wrong.

**D2. The zone as a parameter with the configuration default.** `without_matching_date`, `normalized_name`, `format_fix`, `find_format_fixes`, `build_lists` and `required_name` take `zone`, defaulting to `DEFAULT_ZONE` (Europe/Warsaw). The server passes the configured zone everywhere. `DEFAULT_TIMEZONE` moves to `normalization.py`, since `config.py` already imports from it. Alternative: a required parameter. Rejected to keep the many direct test calls short; every production caller passes the zone.

**D3. `_iOS` after milliseconds only.** The pattern needs exactly nine digits after `_`, so `20130121_150239_iOS` is not read as UTC and keeps its stem.

## Risks / Trade-offs

- [An `_iOS` name written in local time by another tool] → It would no longer match and would keep its stem, as before this change.
- [A caller that forgets the zone gets Europe/Warsaw] → Only tests call the functions without it.

## Migration Plan

Rebuild the `media-mcp` container after the change is merged. The next computation of the lists proposes the short names. To roll back, rebuild the previous image.
