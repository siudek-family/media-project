# Spec Delta

## ADDED Requirements

### Requirement: A leading Windows Phone day is left out down to its counter when it matches

A stem that starts with `WP_`, a day written `yyyyMMdd`, `_` and exactly three digits SHALL be judged as if written without `WP_`, under the rules for a leading day. When the stem is kept, it SHALL be kept as it was written.

#### Scenario: Matching day
- **WHEN** `2013/03/WP_20130319_001.jpg` was captured at 2013-03-19 09:36:16
- **THEN** its normalized name is `20130319-093616.001.jpg`, it is proposed under that name, and `rename_media_file` accepts that name

#### Scenario: More after the counter
- **WHEN** `2013/03/WP_20130319_001_HDR.jpg` was captured at 2013-03-19 09:36:16
- **THEN** its normalized name is `20130319-093616.001_HDR.jpg`

#### Scenario: Another day
- **WHEN** `2013/03/WP_20130320_001.jpg` was captured at 2013-03-19 09:36:16
- **THEN** its normalized name keeps the stem: `20130319-093616.WP_20130320_001.jpg`

#### Scenario: Windows 10 Mobile name
- **WHEN** `2013/03/WP_20130319_09_36_16_Pro.jpg` was captured at 2013-03-19 09:36:16
- **THEN** its normalized name keeps the stem: `20130319-093616.WP_20130319_09_36_16_Pro.jpg`

#### Scenario: Name renamed with the long stem
- **WHEN** the index holds `2013/03/20130319-093616.WP_20130319_001.jpg`
- **THEN** it is listed as a format fix with the name `20130319-093616.001.jpg`, and `rename_media_file` accepts that rename
