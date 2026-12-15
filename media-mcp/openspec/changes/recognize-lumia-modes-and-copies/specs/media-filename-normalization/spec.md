# Spec Delta

## ADDED Requirements

### Requirement: A camera mode name keeps only the mode when saved up to two minutes later

A stem that consists of a day `yyyyMMdd`, `_`, a time `HH_mm_ss`, `_`, and `Selfie`, `Pro` or `Smart` not followed by a letter, then any text, SHALL be reduced to the text from the mode on when the written day and time is from one second before the capture time to 120 seconds after it. Otherwise the stem SHALL be judged as before.

#### Scenario: Selfie saved ten seconds later
- **WHEN** `2014/10/20141023_21_02_02_Selfie.jpg` was captured at 2014-10-23 21:01:52
- **THEN** its normalized name is `20141023-210152.Selfie.jpg`, it is proposed under that name, and `rename_media_file` accepts that name

#### Scenario: Saved more than two minutes later
- **WHEN** `2014/10/20141025_12_14_48_Selfie.jpg` was captured at 2014-10-25 11:10:18
- **THEN** its normalized name keeps the stem: `20141025-111018.20141025_12_14_48_Selfie.jpg`

#### Scenario: Name renamed with the long stem
- **WHEN** the index holds `2014/10/20141023-210152.20141023_21_02_02_Selfie.jpg`
- **THEN** it is listed as a format fix with the name `20141023-210152.Selfie.jpg`

### Requirement: A day and time written yyyyMMdd HH.mm.ss counts as the compact form

A leading `yyyyMMdd`, whitespace or `_`, and `HH.mm.ss` SHALL be judged as `yyyyMMdd_HHmmss`, with the same tolerance, and the stem SHALL be kept as written when it does not match.

#### Scenario: Time one second later
- **WHEN** `2013/10/20131031 19.46.52.jpg` was captured at 2013-10-31 19:46:51
- **THEN** its normalized name is `20131031-194651.jpg`

#### Scenario: Another time
- **WHEN** `2013/10/20131031 19.46.58.jpg` was captured at 2013-10-31 19:46:51
- **THEN** its normalized name keeps the stem: `20131031-194651.20131031_19.46.58.jpg`

### Requirement: A copy marker goes with a leading date that is left out

When a stem ends in whitespace and digits, and the stem without them loses a leading date and keeps something else, the normalized name SHALL use that shorter stem, with the lowest free `-N` suffix. Otherwise the marker SHALL stay in the stem.

#### Scenario: Copy next to the original
- **WHEN** `2014/10/20141026_006 1.jpg` was captured at 2014-10-26 09:46:54 and the folder holds `20141026-094654.006.jpg`
- **THEN** its normalized name is `20141026-094654-1.006.jpg`, and `rename_media_file` accepts that name

#### Scenario: Marker without a date
- **WHEN** `2014/10/Wakacje 1.jpg` was captured at 2014-10-26 09:46:54
- **THEN** its normalized name is `20141026-094654.Wakacje_1.jpg`
