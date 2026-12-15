# Spec Delta

## ADDED Requirements

### Requirement: A leading Windows Phone Smart Shoot date and time is left out down to SmartShoot when it is up to a minute later

A stem that starts with `WP_`, a day written `yyyyMMdd`, `_`, a time written `HH_mm_ss` and `_SmartShoot` SHALL lose everything before `SmartShoot` when that day and time are from one second before the capture time to 60 seconds after it. Otherwise the stem SHALL be kept as it was written.

#### Scenario: Saved later than the capture
- **WHEN** `2013/07/WP_20130727_17_00_11_SmartShoot.jpg` was captured at 2013-07-27 16:59:47
- **THEN** its normalized name is `20130727-165947.SmartShoot.jpg`, it is proposed under that name, and `rename_media_file` accepts that name

#### Scenario: More after SmartShoot
- **WHEN** `2013/07/WP_20130727_17_00_11_SmartShoot_2.jpg` was captured at 2013-07-27 16:59:47
- **THEN** its normalized name is `20130727-165947.SmartShoot_2.jpg`

#### Scenario: More than a minute later
- **WHEN** `2013/07/WP_20130727_17_00_48_SmartShoot.jpg` was captured at 2013-07-27 16:59:47
- **THEN** its normalized name keeps the stem: `20130727-165947.WP_20130727_17_00_48_SmartShoot.jpg`

#### Scenario: Another day
- **WHEN** `2013/07/WP_20130728_17_00_11_SmartShoot.jpg` was captured at 2013-07-27 16:59:47
- **THEN** its normalized name keeps the stem: `20130727-165947.WP_20130728_17_00_11_SmartShoot.jpg`

#### Scenario: Name renamed with the long stem
- **WHEN** the index holds `2013/07/20130727-165947.WP_20130727_17_00_11_SmartShoot.jpg`
- **THEN** it is listed as a format fix with the name `20130727-165947.SmartShoot.jpg`, and `rename_media_file` accepts that rename
