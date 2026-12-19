# Spec Delta

## ADDED Requirements

### Requirement: Android videos from a trip take the start time from their name

When the capture date comes from QuickTime `CreateDate` or `MediaCreateDate` converted from UTC, the file name starts with `yyyyMMdd_HHmmss` or `VID_yyyyMMdd_HHmmss` not followed by a digit, and the converted date minus QuickTime `Duration` does not confirm that time, the capture time SHALL be the time in the name when it is at most three seconds from the UTC date minus `Duration`, or else from the UTC date itself, plus an allowed offset. Otherwise the capture date SHALL be taken as before.

#### Scenario: Video that records its start in UTC on a trip
- **WHEN** `2019/08/20190804_111512.mp4` has QuickTime `CreateDate` `2019:08:04 08:15:12` and `Duration` `8.759`, and the configured time zone is `Europe/Warsaw`
- **THEN** its capture date is 2019-08-04 11:15:12 from `QuickTime:CreateDate at UTC+03:00`
- **AND** its normalized name is `20190804-111512.mp4`

#### Scenario: Video that records its end in UTC on a trip
- **WHEN** `VID_20190804_111512.mp4` has QuickTime `CreateDate` `2019:08:04 08:15:21` and `Duration` `8.759`, and the configured time zone is `Europe/Warsaw`
- **THEN** its capture date is 2019-08-04 11:15:12 from `QuickTime:CreateDate - QuickTime:Duration at UTC+03:00`

#### Scenario: The configured offset is not judged again
- **WHEN** `20170112_173339.mp4` has QuickTime `CreateDate` `2017:01:12 16:33:40` and `Duration` `36.4240625`, and the configured time zone is `Europe/Warsaw` at UTC+01:00
- **THEN** its capture date is 2017-01-12 17:33:40 from `QuickTime:CreateDate`

#### Scenario: Name too far from any start
- **WHEN** `20190804_111512.mp4` has QuickTime `CreateDate` `2019:08:04 08:15:16` and `Duration` `8.759`, or `20190804_112212.mp4` has QuickTime `CreateDate` `2019:08:04 08:15:12`, or `20190805_001512.mp4` has QuickTime `CreateDate` `2019:08:04 08:15:12`
- **THEN** its capture date is taken from `QuickTime:CreateDate` as before

### Requirement: Allowed offsets and the reported source of a trip start

An allowed offset SHALL be a whole number of quarter hours from UTC-12:00 to UTC+14:00 that differs from the offset of the configured time zone at that date. The source SHALL be reported as the tag, followed by ` - QuickTime:Duration` when the length was subtracted, and then by ` at UTC+hh:mm` or ` at UTC-hh:mm`. Voice recordings named `yyyy-MM-dd-HHmmss` SHALL NOT be judged at another offset.

#### Scenario: Offset of half an hour or west of UTC
- **WHEN** `20190804_134512.mp4` or `20190804_041512.mp4` has QuickTime `CreateDate` `2019:08:04 08:15:12` and `Duration` `8.759`, and the configured time zone is `Europe/Warsaw`
- **THEN** its capture date is the time in the name, from `QuickTime:CreateDate at UTC+05:30` or `QuickTime:CreateDate at UTC-04:00`

#### Scenario: Camera that writes local time as UTC
- **WHEN** `2024/04/20240416_192119_028.MP4`, from a wildlife camera without make, model or time zone, has QuickTime `CreateDate` `2024:04:16 19:21:49` and `Duration` `30.1`, and the configured time zone is `Europe/Warsaw`
- **THEN** its capture date is 2024-04-16 19:21:19 from `QuickTime:CreateDate - QuickTime:Duration at UTC+00:00`
- **AND** its normalized name is `20240416-192119.028.mp4`

#### Scenario: Voice recording
- **WHEN** `2019-08-04-111512.m4a` has QuickTime `CreateDate` `2019:08:04 08:15:12` and `Duration` `8.759`, and the configured time zone is `Europe/Warsaw`
- **THEN** its capture date is 2019-08-04 10:15:12 from `QuickTime:CreateDate`
