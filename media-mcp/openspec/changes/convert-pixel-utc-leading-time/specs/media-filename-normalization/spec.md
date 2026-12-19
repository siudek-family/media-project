# Spec Delta

## ADDED Requirements

### Requirement: A leading Pixel UTC time is converted and left out when it matches

A stem that starts with `yyyyMMdd_HHmmssfff` with no digit after it SHALL be judged as if that part were the UTC time converted to the configured time zone and written `yyyyMMdd_HHmmss`, with a `.` right after it read as `_`. When it then matches, it SHALL be left out as a leading day and full time are; otherwise the stem SHALL be judged as written.

#### Scenario: Pixel photo in winter
- **WHEN** `2021/01/20210113_090544479.jpg` was captured at 2021-01-13 10:05:44 in Europe/Warsaw
- **THEN** its normalized name is `20210113-100544.jpg`

#### Scenario: Night Sight photo
- **WHEN** `2020/12/20201204_190319447.NIGHT.jpg` was captured at 2020-12-04 20:03:19 in Europe/Warsaw
- **THEN** its normalized name is `20201204-200319.NIGHT.jpg`

#### Scenario: Time that does not match after the conversion
- **WHEN** `2006/10/20061020_171154123.jpg` was captured at 2006-10-20 20:11:54 in Europe/Warsaw
- **THEN** its normalized name is `20061020-201154.171154123.jpg`

### Requirement: A noon XMP date gives way to a UserData time on the same day

When the first usable capture date is an XMP `DateCreated` of exactly 12:00:00 and UserData `DateTimeOriginal` is a usable date and time on the same local day, the capture date SHALL be the UserData time, reported with that tag.

#### Scenario: iPhone video whose day was corrected at noon
- **WHEN** `2020/01/20200125 IMG_1328.mp4` has XMP `DateCreated` `2020:01:25 12:00:00+01:00`, UserData `DateTimeOriginal` `2020:01:25 14:21:56+01:00` and QuickTime `CreateDate` `2020:10:29 19:27:07`
- **THEN** its capture date is 2020-01-25 14:21:56 from `UserData:DateTimeOriginal`, and its normalized name is `20200125-142156.IMG_1328.mp4`

#### Scenario: UserData time on another day
- **WHEN** a video has XMP `DateCreated` `2020:01:25 12:00:00+01:00` and UserData `DateTimeOriginal` `2020:01:24 14:21:56+01:00`
- **THEN** its capture date is 2020-01-25 12:00:00 from `XMP-photoshop:DateCreated`

#### Scenario: XMP time other than noon
- **WHEN** a video has XMP `DateCreated` `2020:01:25 12:00:01+01:00` and UserData `DateTimeOriginal` `2020:01:25 14:21:56+01:00`
- **THEN** its capture date is 2020-01-25 12:00:01 from `XMP-photoshop:DateCreated`
