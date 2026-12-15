# Spec Delta

## ADDED Requirements

### Requirement: A dated album name keeps only its counter when the capture day is in its days

A stem that consists of digits, `_`, a day written with one or two digits, optionally `-` and an end day with one or two digits, `.`, a month with one or two digits, `.`, a four-digit year, and optionally `_` followed by any text SHALL be reduced to its leading digits when the capture day is from the first written day to the end day of that month and year, both included. Otherwise the stem SHALL be kept as it was written.

#### Scenario: Day inside the range
- **WHEN** `2014/08/Wycieczka Kazimierz/001_15-17.08.2014_Kazimierz.jpg` was captured at 2014-08-15 13:39:49
- **THEN** its normalized name is `20140815-133949.001.jpg`, it is proposed under that name, and `rename_media_file` accepts that name

#### Scenario: A single day without a title
- **WHEN** `2014/08/001_16.8.2014.jpg` was captured at 2014-08-16 13:03:20
- **THEN** its normalized name is `20140816-130320.001.jpg`

#### Scenario: Day outside the range
- **WHEN** `2014/08/001_15-17.08.2014_Kazimierz.jpg` was captured at 2014-08-18 09:00:00
- **THEN** its normalized name keeps the stem: `20140818-090000.001_15-17.08.2014_Kazimierz.jpg`

#### Scenario: Impossible date
- **WHEN** `2014/08/001_15-32.08.2014_Kazimierz.jpg` was captured at 2014-08-16 13:03:20
- **THEN** its normalized name keeps the stem: `20140816-130320.001_15-32.08.2014_Kazimierz.jpg`

#### Scenario: Name renamed with the long stem
- **WHEN** the index holds `2014/08/Wycieczka Kazimierz/20140815-133949.001_15-17.08.2014_Kazimierz.jpg`
- **THEN** it is listed as a format fix with the name `20140815-133949.001.jpg`, and `rename_media_file` accepts that rename
