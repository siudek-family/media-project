# Spec Delta

## ADDED Requirements

### Requirement: Android videos take the start time from their name

When the capture date comes from QuickTime `CreateDate` or `MediaCreateDate` converted from UTC, and the file name starts with `yyyyMMdd_HHmmss` or `VID_yyyyMMdd_HHmmss` not followed by a digit, and that time is at most three seconds from the capture date minus QuickTime `Duration`, the capture time SHALL be the time in the name, and its source SHALL be reported as the tag followed by ` - QuickTime:Duration`. Otherwise the capture date SHALL be taken as before. QuickTime `Duration` SHALL be read as a number of seconds; a missing, non-numeric or non-positive length SHALL leave the capture date as before.

#### Scenario: Video named after the start of recording
- **WHEN** `2017/04/Obóz bokserski/VID_20170423_092541.mp4` has QuickTime `CreateDate` `2017:04:23 07:25:54` and `Duration` `12.672`, and the configured time zone is `Europe/Warsaw`
- **THEN** its capture date is 2017-04-23 09:25:41 from `QuickTime:CreateDate - QuickTime:Duration`
- **AND** its normalized name is `20170423-092541.mp4`

#### Scenario: Start two seconds before the computed one
- **WHEN** `2018/11/20181116_205241.mp4` has QuickTime `CreateDate` `2018:11:16 19:53:33` and `Duration` `49.898`, and the configured time zone is `Europe/Warsaw`
- **THEN** its capture date is 2018-11-16 20:52:41

#### Scenario: Video that records its start
- **WHEN** `2017/01/20170112_17_33_39_Pro.mp4` has QuickTime `CreateDate` `2017:01:12 16:33:40` and `Duration` `36.4240625`
- **THEN** its capture date is 2017-01-12 17:33:40 from `QuickTime:CreateDate`

#### Scenario: Name too far from the computed start
- **WHEN** `20170423_091500.mp4` has QuickTime `CreateDate` `2017:04:23 07:15:10` and `Duration` `5.013`
- **THEN** its capture date is 2017-04-23 09:15:10 from `QuickTime:CreateDate`

#### Scenario: A primary date or a local-time camera
- **WHEN** a video named `20170423_091504.mp4` with a matching QuickTime `CreateDate` and `Duration` also has XMP `DateCreated`, or comes from a camera listed in `quicktime_local_time`
- **THEN** the capture date is taken as before, from XMP `DateCreated` or from the QuickTime date used as written
