# Spec Delta

## MODIFIED Requirements

### Requirement: Capture date comes from embedded metadata with ordered fallbacks

The capture date SHALL be taken from the first usable tag in this order: EXIF `DateTimeOriginal`, QuickTime Keys `CreationDate`, EXIF `CreateDate`, XMP `DateCreated`, QuickTime UserData `DateTimeOriginal`, then as fallbacks QuickTime `CreateDate`, QuickTime `MediaCreateDate`, H.264 `DateTimeOriginal`, PNG `CreationTime`, Nikon then RIFF `DateTimeOriginal`, and RIFF `DateCreated` with `TimeCreated`. Filesystem dates SHALL NOT be used; a file with no usable tag SHALL be in neither list.

#### Scenario: Primary tag wins over fallbacks
- **WHEN** a candidate has both EXIF `DateTimeOriginal` and XMP `DateCreated` with different values
- **THEN** the capture date is taken from EXIF `DateTimeOriginal`

#### Scenario: XMP date corrects a wrong video date
- **WHEN** `2022/07/clip.MP4` has QuickTime `CreateDate` `2022:07:31 22:17:58` and XMP `DateCreated` `2022-07-31T22:17:28+02:00`, and the configured time zone is `Europe/Warsaw`
- **THEN** the capture time is 2022-07-31 22:17:28, and the file is proposed as `20220731-221728.clip.mp4` instead of being reported as misplaced

#### Scenario: XMP date without a time is skipped
- **WHEN** a video has XMP `DateCreated` `2019-08-10` and a valid QuickTime `CreateDate`
- **THEN** the capture date is taken from QuickTime `CreateDate`

#### Scenario: UserData date corrects a converted video
- **WHEN** `2019/08/IMG_0927.MP4` has QuickTime `CreateDate` `2020:11:09 11:00:28` and UserData `DateTimeOriginal` `2019:08:10 17:51:36+03:00`, and the configured time zone is `Europe/Warsaw`
- **THEN** the capture time is 2019-08-10 17:51:36, as written, and the file is proposed as `20190810-175136.IMG_0927.mp4` instead of being reported as misplaced

#### Scenario: Added XMP date precedes the UserData date
- **WHEN** a video has XMP `DateCreated` `2019-11-10T09:43:11+01:00` and UserData `DateTimeOriginal` `2019:11:10 09:40:00+01:00`
- **THEN** the capture date is taken from XMP `DateCreated`

#### Scenario: UserData date without a time is skipped
- **WHEN** a video has UserData `DateTimeOriginal` `2019:08:10` and a valid QuickTime `CreateDate`
- **THEN** the capture date is taken from QuickTime `CreateDate`

#### Scenario: Fallback used when primary tags are absent
- **WHEN** a candidate video has no EXIF, Keys, XMP or UserData date tags but has QuickTime `MediaCreateDate`
- **THEN** the capture date is derived from QuickTime `MediaCreateDate`

#### Scenario: Zero or malformed dates are ignored
- **WHEN** a tag holds `0000:00:00 00:00:00` or a value that is not a valid date and time
- **THEN** that tag is skipped and the next tag in order is tried

#### Scenario: No usable date
- **WHEN** a candidate has no usable date tag, for example an image whose metadata a messaging app stripped
- **THEN** the file appears in neither the rename-candidate list nor the misplaced list

#### Scenario: Nikon camera video
- **WHEN** an `.AVI` file in `2010/08` has no other date tag and has Nikon `DateTimeOriginal` `2010:08:06 17:50:55`
- **THEN** the capture time is 2010-08-06 17:50:55, as written

#### Scenario: RIFF original date
- **WHEN** an `.AVI` file has no other date tag and has RIFF `DateTimeOriginal` `2008:07:17 12:20:02`
- **THEN** the capture time is 2008-07-17 12:20:02

#### Scenario: RIFF date and time of a sound recording
- **WHEN** a `.WAV` file has RIFF `DateCreated` `2011:01:28` and `TimeCreated` `21:53:40.000`
- **THEN** the capture time is 2011-01-28 21:53:40

#### Scenario: RIFF date without a time
- **WHEN** a file has RIFF `DateCreated` but no `TimeCreated`, and no other usable date tag
- **THEN** the file appears in neither the rename-candidate list nor the misplaced list
