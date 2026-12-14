# Spec Delta

## ADDED Requirements

### Requirement: A leading UTC date and time written by OneDrive for iPhone is left out when it matches

A stem that starts with `yyyyMMdd_HHmmss`, three more digits and `_iOS` SHALL be read as a UTC date and time, converted to the configured time zone, and judged as if that part were written `yyyyMMdd_HHmmss` in that zone, under the rules for a leading day and a full time after it. When the stem is kept, it SHALL be kept as it was written.

#### Scenario: Winter time
- **WHEN** `2013/01/20130121_150239000_iOS.jpg` was captured at 2013-01-21 16:02:39 and the time zone is Europe/Warsaw
- **THEN** its normalized name is `20130121-160239.jpg`, it is proposed under that name, and `rename_media_file` accepts that name

#### Scenario: Summer time
- **WHEN** `2013/07/20130721_150239000_iOS.jpg` was captured at 2013-07-21 17:02:39 and the time zone is Europe/Warsaw
- **THEN** its normalized name is `20130721-170239.jpg`

#### Scenario: More after the marker
- **WHEN** `2013/01/20130121_150239000_iOS_HDR.jpg` was captured at 2013-01-21 16:02:39 and the time zone is Europe/Warsaw
- **THEN** its normalized name is `20130121-160239.HDR.jpg`

#### Scenario: Local time written in the name
- **WHEN** `2013/01/20130121_160239000_iOS.jpg` was captured at 2013-01-21 16:02:39 and the time zone is Europe/Warsaw
- **THEN** its normalized name keeps the stem: `20130121-160239.20130121_160239000_iOS.jpg`

#### Scenario: Name without milliseconds
- **WHEN** `2013/01/20130121_150239_iOS.jpg` was captured at 2013-01-21 16:02:39 and the time zone is Europe/Warsaw
- **THEN** its normalized name keeps the stem: `20130121-160239.20130121_150239_iOS.jpg`

#### Scenario: Name renamed with the long stem
- **WHEN** the index holds `2013/01/20130121-160239.20130121_150239000_iOS.jpg` and the time zone is Europe/Warsaw
- **THEN** it is listed as a format fix with the name `20130121-160239.jpg`, and `rename_media_file` accepts that rename
