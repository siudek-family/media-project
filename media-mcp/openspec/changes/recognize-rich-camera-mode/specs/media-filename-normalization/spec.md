# Spec Delta

## ADDED Requirements

### Requirement: Rich is a camera mode

A camera mode name SHALL also be recognized when the mode is `Rich` not followed by a letter, with the same window and the same optional `WP_` prefix as `Selfie`, `Pro` and `Smart`.

#### Scenario: Rich photo
- **WHEN** `2016/10/20161015_20_01_37_Rich.jpg` was captured at 2016-10-15 20:01:38
- **THEN** its normalized name is `20161015-200138.Rich.jpg`

#### Scenario: Phone copy of a Rich photo
- **WHEN** `2016/10/WP_20161016_14_03_56_Rich.jpg` was captured at 2016-10-16 14:03:58
- **THEN** its normalized name is `20161016-140358.Rich.jpg`, with the next free `-N` suffix when that name is taken

#### Scenario: Second version next to the photo and its copy
- **WHEN** `2016/10/20161015_20_01_37_Rich (2).jpg` was captured at 2016-10-15 20:01:38 and the folder holds `20161015-200138.Rich.jpg` and `20161015-200138-1.Rich.jpg`
- **THEN** its normalized name is `20161015-200138-2.Rich.jpg`

#### Scenario: Another word
- **WHEN** `2016/10/20161015_20_01_37_Richer.jpg` was captured at 2016-10-15 20:01:38
- **THEN** its normalized name is `20161015-200138.20_01_37_Richer.jpg`

## MODIFIED Requirements

### Requirement: A camera mode name keeps only the mode when saved up to two minutes later

A stem that consists of a day `yyyyMMdd`, `_`, a time `HH_mm_ss`, `_`, and `Selfie`, `Pro`, `Smart` or `Rich` not followed by a letter, then any text, SHALL be reduced to the text from the mode on when the written day and time is from four seconds before the capture time to 120 seconds after it. Otherwise the stem SHALL be judged as before.

#### Scenario: Pro named four seconds before
- **WHEN** `2016/07/20160731_12_31_53_Pro.jpg` was captured at 2016-07-31 12:31:57
- **THEN** its normalized name is `20160731-123157.Pro.jpg`

#### Scenario: Named five seconds before
- **WHEN** `2014/10/20141023_21_01_47_Selfie.jpg` was captured at 2014-10-23 21:01:52
- **THEN** its normalized name keeps the stem: `20141023-210152.20141023_21_01_47_Selfie.jpg`
