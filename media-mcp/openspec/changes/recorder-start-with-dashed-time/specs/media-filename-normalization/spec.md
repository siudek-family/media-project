# Spec Delta

## ADDED Requirements

### Requirement: A recording named yyyy-MM-dd HH-mm-ss takes its start from the name

An `.m4a` recording whose name starts with `yyyy-MM-dd`, whitespace and `HH-mm-ss` not followed by a digit SHALL be judged like one that starts with `yyyy-MM-dd-HHmmss`: the capture time SHALL be the time in the name when QuickTime `CreateDate` minus `Duration` is at most six seconds from it, or when `CreateDate` is from a minute before it to three seconds after it. A leading `yyyy-MM-dd HH-mm-ss` SHALL be judged as `yyyyMMdd_HHmmss` when the date that only repeats the capture date is left out, and SHALL be kept as written when it does not match.

#### Scenario: Call recording named after its start
- **WHEN** `2025/11/2025-11-30 22-03-40 (phone) Jan Kowalski (123 456 789) ↙.m4a` has QuickTime `CreateDate` `2025:11:30 21:05:24` and `Duration` `103.392`, and the configured time zone is `Europe/Warsaw`
- **THEN** its capture date is 2025-11-30 22:03:40 from `QuickTime:CreateDate - QuickTime:Duration`
- **AND** its normalized name is `20251130-220340.(phone)_Jan_Kowalski_(123_456_789)_↙.m4a`

#### Scenario: Name that does not confirm the start
- **WHEN** `2018-09-09 10-52-16.mp4` is not an `.m4a` recording, or `2018-09-09 25-52-16.m4a` has an hour that is no time
- **THEN** its capture date is taken from `QuickTime:CreateDate` as before

#### Scenario: Time that does not match the capture date
- **WHEN** `2011-11-16 23-00-44 (phone) Ola.m4a` is captured at 2011-11-16 23:00:40
- **THEN** its normalized name is `20111116-230040.2011-11-16_23-00-44_(phone)_Ola.m4a`
