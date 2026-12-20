# Spec Delta

## ADDED Requirements

### Requirement: The start in a recording name is confirmed within six seconds

Where the start time in the name of an Android video, of an Android video judged at another offset, or of a voice recording `yyyy-MM-dd-HHmmss.m4a` confirmed by its end is required to be at most three seconds from the start that the QuickTime date and `Duration` give, it SHALL instead be at most six seconds from it. A video name that starts with `yyyyMMddHHmmss` not followed by a digit SHALL be judged as one that starts with `yyyyMMdd_HHmmss`.

#### Scenario: Start a few seconds before the computed one
- **WHEN** `2023/10/20231007_134558.mp4` has QuickTime `CreateDate` `2023:10:07 11:48:55` and `Duration` `173.8`, and the configured time zone is `Europe/Warsaw`
- **THEN** its capture date is 2023-10-07 13:45:58 from `QuickTime:CreateDate - QuickTime:Duration`
- **AND** its normalized name is `20231007-134558.mp4`

#### Scenario: Name without the separator
- **WHEN** `2023/07/20230719225127.mp4` has QuickTime `CreateDate` `2023:07:19 20:51:42` and `Duration` `13.0`, and the configured time zone is `Europe/Warsaw`
- **THEN** its capture date is 2023-07-19 22:51:27 from `QuickTime:CreateDate - QuickTime:Duration`
- **AND** its normalized name is `20230719-225127.mp4`

#### Scenario: Name too far from the computed start
- **WHEN** `20170423_091458.mp4` or `20170423_091512.mp4` has QuickTime `CreateDate` `2017:04:23 07:15:10` and `Duration` `5.013`, or `2023/01/20230128_174633.mp4` has `CreateDate` `2023:01:28 16:47:10` and `Duration` `6.93`
- **THEN** its capture date is taken from `QuickTime:CreateDate`

#### Scenario: Trip video seven seconds off
- **WHEN** `20190804_111512.mp4` has QuickTime `CreateDate` `2019:08:04 08:15:28` and `Duration` `8.759`, or `CreateDate` `2019:08:04 08:15:05` without `Duration`, and the configured time zone is `Europe/Warsaw`
- **THEN** its capture date is taken from `QuickTime:CreateDate`

### Requirement: A leading yyyyMMddHHmmss repeats the date

A stem that starts with `yyyyMMddHHmmss` not followed by a digit SHALL be judged as if written `yyyyMMdd_HHmmss` when the date that only repeats the capture date is left out, and SHALL be kept as written when it does not match.

#### Scenario: Compact date and time that matches
- **WHEN** `20111116230037_x.mp4` is captured at 2011-11-16 23:00:40
- **THEN** its normalized name is `20111116-230040.x.mp4`

#### Scenario: Compact date and time that does not match
- **WHEN** `20111116230044.mp4` or `201111162300401.mp4` is captured at 2011-11-16 23:00:40
- **THEN** its normalized name is `20111116-230040.20111116230044.mp4` or `20111116-230040.201111162300401.mp4`
