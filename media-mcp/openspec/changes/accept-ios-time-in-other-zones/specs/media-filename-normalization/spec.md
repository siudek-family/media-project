# Spec Delta

## ADDED Requirements

### Requirement: A leading UTC date and time written by OneDrive for iPhone is left out when it matches in another time zone

When a stem that starts with `yyyyMMdd_HHmmss`, three more digits and `_iOS` keeps that part after conversion to the configured time zone, that UTC date and time SHALL also be judged with every offset of a whole number of quarter hours from UTC−12:00 to UTC+14:00 other than zero, as if written `yyyyMMdd_HHmmss` at that offset, under the rules for a leading day and a full time after it. When no offset matches, the stem SHALL be kept as it was written.

#### Scenario: Photo taken on Greek summer time
- **WHEN** `2015/08/Grecja/20150812_134119217_iOS.jpg` was captured at 2015-08-12 16:41:19 and the time zone is Europe/Warsaw
- **THEN** its normalized name is `20150812-164119.jpg`, it is proposed under that name, and `rename_media_file` accepts that name

#### Scenario: Quarter-hour offset
- **WHEN** `2015/08/20150812_134119000_iOS.jpg` was captured at 2015-08-12 19:26:19, which is UTC+05:45, and the time zone is Europe/Warsaw
- **THEN** its normalized name is `20150812-192619.jpg`

#### Scenario: Offset beyond UTC+14:00
- **WHEN** `2015/08/20150812_134119000_iOS.jpg` was captured at 2015-08-13 04:41:19 and the time zone is Europe/Warsaw
- **THEN** its normalized name keeps the stem: `20150813-044119.20150812_134119000_iOS.jpg`

#### Scenario: Difference that is no time zone
- **WHEN** `2015/08/20150812_134119000_iOS.jpg` was captured at 2015-08-12 16:51:19 and the time zone is Europe/Warsaw
- **THEN** its normalized name keeps the stem: `20150812-165119.20150812_134119000_iOS.jpg`

#### Scenario: Name in local time
- **WHEN** `2013/01/20130121_160239000_iOS.jpg` was captured at 2013-01-21 16:02:39 and the time zone is Europe/Warsaw
- **THEN** its normalized name keeps the stem: `20130121-160239.20130121_160239000_iOS.jpg`
