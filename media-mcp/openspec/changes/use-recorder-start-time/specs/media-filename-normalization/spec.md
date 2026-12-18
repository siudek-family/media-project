# Spec Delta

## ADDED Requirements

### Requirement: Voice recordings take the start time from their name

When the capture date comes from QuickTime `CreateDate` or `MediaCreateDate` converted from UTC, and the file name ends with `.m4a` in any case and starts with `yyyy-MM-dd-HHmmss` not followed by a digit, the capture time SHALL be the time in the name when the recording confirms it. Otherwise the capture date SHALL be taken as before.

#### Scenario: Another file type
- **WHEN** `2018-09-09-105216.mp4` has QuickTime `CreateDate` `2018:09:09 08:51:40`
- **THEN** its capture date is 2018-09-09 10:51:40 from `QuickTime:CreateDate`

### Requirement: A recording confirms its start by its end or by a nearby date

The time in a voice recording name SHALL count as confirmed when the QuickTime date minus QuickTime `Duration` is at most three seconds from it, with the source reported as the tag followed by ` - QuickTime:Duration`, or else when the QuickTime date is from 60 seconds before it to three seconds after it, with the source reported as `file name near ` followed by the tag.

#### Scenario: Recording that writes its end
- **WHEN** `2018/09/2018-09-08-120331.m4a` has QuickTime `CreateDate` `2018:09:08 10:08:48` and `Duration` `317`, and the configured time zone is `Europe/Warsaw`
- **THEN** its capture date is 2018-09-08 12:03:31 from `QuickTime:CreateDate - QuickTime:Duration`
- **AND** its normalized name is `20180908-120331.m4a`

#### Scenario: Recording that writes a time before its start
- **WHEN** `2018/09/2018-09-09-105216.m4a` has QuickTime `CreateDate` `2018:09:09 08:51:40` and `Duration` `72`, and the configured time zone is `Europe/Warsaw`
- **THEN** its capture date is 2018-09-09 10:52:16 from `file name near QuickTime:CreateDate`
- **AND** its normalized name is `20180909-105216.m4a`

#### Scenario: Date too far from the name
- **WHEN** `2018-09-09-105216.m4a` has QuickTime `CreateDate` `2018:09:09 08:51:15` or `2018:09:09 08:52:20` and `Duration` `72`
- **THEN** its capture date is taken from `QuickTime:CreateDate` as before

### Requirement: A leading yyyy-MM-dd-HHmmss repeats the date

A leading `yyyy-MM-dd-HHmmss` not followed by a digit SHALL be judged like `yyyyMMdd_HHmmss` when the normalized name leaves out a date that repeats the capture time, and SHALL be kept as written otherwise.

#### Scenario: Recording renamed at its start
- **WHEN** `2018-09-08-120331.m4a` is captured at 2018-09-08 12:03:31
- **THEN** its normalized name is `20180908-120331.m4a`

#### Scenario: Recording renamed at another time
- **WHEN** `2018-09-08-120331.m4a` is captured at 2018-09-08 12:08:48
- **THEN** its normalized name is `20180908-120848.2018-09-08-120331.m4a`
