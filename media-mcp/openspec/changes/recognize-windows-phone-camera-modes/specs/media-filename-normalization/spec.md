# Spec Delta

## ADDED Requirements

### Requirement: A camera mode name with the WP_ prefix keeps only the mode

A stem that consists of `WP_`, a day `yyyyMMdd`, `_`, a time `HH_mm_ss`, `_`, and `Selfie`, `Pro` or `Smart` not followed by a letter, then any text, SHALL be reduced to the text from the mode on under the same conditions as the same stem without `WP_`. Otherwise the stem SHALL be judged as before.

#### Scenario: Phone copy next to the renamed photo
- **WHEN** `2016/04/WP_20160426_14_21_45_Pro.jpg` was captured at 2016-04-26 14:21:46 and the folder holds `20160426-142146.Pro.jpg`
- **THEN** its normalized name is `20160426-142146-1.Pro.jpg`, it is proposed under that name, and `rename_media_file` accepts that name

#### Scenario: Saved more than two minutes later
- **WHEN** `2014/10/WP_20141023_21_03_53_Pro.jpg` was captured at 2014-10-23 21:01:52
- **THEN** its normalized name keeps the stem: `20141023-210152.WP_20141023_21_03_53_Pro.jpg`

#### Scenario: Name renamed with the long stem
- **WHEN** the index holds `2016/04/20160426-142146.WP_20160426_14_21_45_Pro.jpg`
- **THEN** it is listed as a format fix with the name `20160426-142146.Pro.jpg`

#### Scenario: Windows Phone time before Pro
- **WHEN** `2013/03/WP_20130319_09_36_16_Pro.jpg` was captured at 2013-03-19 09:36:16
- **THEN** its normalized name is `20130319-093616.Pro.jpg`, which replaces the scenario of `recognize-windows-phone-day` in which it kept the stem

### Requirement: A copy marker in parentheses goes with a leading date that is left out

When a stem ends in whitespace and digits in parentheses, it SHALL be treated like a stem that ends in whitespace and digits: the marker is left out together with a leading date that is left out, unless nothing else would remain, and the name gets the lowest free `-N` suffix.

#### Scenario: Copy marker in parentheses alone
- **WHEN** `2016/03/20160308_001 (2).jpg` was captured at 2016-03-08 08:33:01 and the folder holds no other file of that name
- **THEN** its normalized name is `20160308-083301.001.jpg`

#### Scenario: Copy marker in parentheses next to the original
- **WHEN** `2014/10/20141026_006 (2).jpg` was captured at 2014-10-26 09:46:54 and the folder holds `20141026-094654.006.jpg`
- **THEN** its normalized name is `20141026-094654-1.006.jpg`

#### Scenario: Without a date
- **WHEN** `2014/10/Wakacje (2).jpg` was captured at 2014-10-26 09:46:54
- **THEN** its normalized name is `20141026-094654.Wakacje_(2).jpg`

## MODIFIED Requirements

### Requirement: A camera mode name keeps only the mode when saved up to two minutes later

A stem that consists of a day `yyyyMMdd`, `_`, a time `HH_mm_ss`, `_`, and `Selfie`, `Pro` or `Smart` not followed by a letter, then any text, SHALL be reduced to the text from the mode on when the written day and time is from three seconds before the capture time to 120 seconds after it. Otherwise the stem SHALL be judged as before.

#### Scenario: Pro named three seconds before
- **WHEN** `2016/06/20160615_14_41_25_Pro.jpg` was captured at 2016-06-15 14:41:28
- **THEN** its normalized name is `20160615-144128.Pro.jpg`

#### Scenario: Named four seconds before
- **WHEN** `2014/10/20141023_21_01_48_Selfie.jpg` was captured at 2014-10-23 21:01:52
- **THEN** its normalized name keeps the stem: `20141023-210152.20141023_21_01_48_Selfie.jpg`
