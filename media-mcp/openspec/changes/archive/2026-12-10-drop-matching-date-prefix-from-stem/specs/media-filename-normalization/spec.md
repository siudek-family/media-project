# Spec Delta

## ADDED Requirements

### Requirement: A leading day that matches the name date is left out

When the stem starts with the day of the normalized name's date as `yyyyMMdd`, followed by separators or the end of the stem, the normalized name SHALL use the stem without that day and those separators. Only `_` and `-` are separators; whitespace next to the day SHALL keep the stem, judged before whitespace is replaced by `_`. This SHALL be repeated while the rest starts with the same day. Any other stem SHALL be kept.

#### Scenario: Day before a camera name
- **WHEN** `2006/10/20061020_DSCN1111.MOV` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.DSCN1111.mov`, it is proposed under that name, and `rename_media_file` accepts that name

#### Scenario: Space after the day
- **WHEN** `2006/10/20061020 Wakacje.jpg` or `2006/10/20061020 - Wakacje.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name keeps the stem: `20061020-201154.20061020_Wakacje.jpg` or `20061020-201154.20061020_-_Wakacje.jpg`

#### Scenario: Prefixed name whose underscore was a space
- **WHEN** the index holds `2006/10/20061020-201154.20061020_Wakacje.jpg`
- **THEN** it is listed as a format fix with the name `20061020-201154.Wakacje.jpg`

#### Scenario: Day differs from the capture date
- **WHEN** `2006/10/20061020_DSCN1111.MOV` was captured at 2006-10-21 00:30:00
- **THEN** its normalized name is `20061021-003000.20061020_DSCN1111.mov`

#### Scenario: No separator after the day
- **WHEN** `2006/10/200610201234.jpg`, `2006/10/20061020DSCN1111.jpg` or `2006/10/20061020.DSCN1111.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name keeps the stem: `20061020-201154.200610201234.jpg`, `20061020-201154.20061020DSCN1111.jpg` or `20061020-201154.20061020.DSCN1111.jpg`

#### Scenario: Repeated day
- **WHEN** `2006/10/20061020_20061020_DSCN1111.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.DSCN1111.jpg`

#### Scenario: Name renamed with a repeated day
- **WHEN** the index holds `2006/10/20061020-201154.20061020_DSCN1111.mov`
- **THEN** it is listed as a format fix with the name `20061020-201154.DSCN1111.mov`, and `rename_media_file` accepts that rename

#### Scenario: Result is stable
- **WHEN** the index holds `2006/10/20061020-201154.DSCN1111.mov`
- **THEN** it is not listed in any group

### Requirement: A full time after the leading day is left out when it matches

When a matching leading day is followed by separators and exactly 6 digits, the digits and the separators after them SHALL be left out with the day if they equal the `HHmmss` of the name date and end at a separator or the end of the stem; otherwise the stem SHALL be kept, including the day. A number of any other length SHALL be kept as part of the rest, even when it equals part of the time.

#### Scenario: Full time that matches
- **WHEN** `2006/10/20061020_201154_001.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.001.jpg`

#### Scenario: Full time that differs
- **WHEN** `2006/10/20061020_201155_001.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.20061020_201155_001.jpg`

#### Scenario: Full time without a separator after it
- **WHEN** `2006/10/20061020_201154(0).jpg` or `2006/10/20061020_201155 001.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name keeps the stem: `20061020-201154.20061020_201154(0).jpg` or `20061020-201154.20061020_201155_001.jpg`

#### Scenario: Space after the separator that follows the time
- **WHEN** `2006/10/20061020_201154_ foo.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name keeps the stem: `20061020-201154.20061020_201154__foo.jpg`

#### Scenario: Shorter number
- **WHEN** `2006/10/20061020_20.jpg`, `2006/10/20061020_2011.jpg` or `2006/10/20061020_0012.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.20.jpg`, `20061020-201154.2011.jpg` or `20061020-201154.0012.jpg`

### Requirement: A day range at the start of a stem is kept

When a matching leading day is followed by separators that include a `-` and then by digits, the stem SHALL be kept, including the day, unless those digits are the matching full time or the same day again.

#### Scenario: Range of days
- **WHEN** `2006/10/20061020-21_Wycieczka.jpg` was captured at 2006-10-20 21:15:00
- **THEN** its normalized name is `20061020-211500.20061020-21_Wycieczka.jpg`

#### Scenario: Range of full dates
- **WHEN** `2006/10/20061020-20061022_Wycieczka.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.20061020-20061022_Wycieczka.jpg`

#### Scenario: Range written with spaces
- **WHEN** `2006/10/20061020 - 20061022 Wycieczka.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.20061020_-_20061022_Wycieczka.jpg`, and a file with that name is not listed as a format fix

#### Scenario: Matching time after a hyphen
- **WHEN** `2006/10/20061020-201154_DSCN1111.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.DSCN1111.jpg`

### Requirement: A stem of only the day and full time may hold a space

A stem that is only the matching day and the matching full time with whitespace between them SHALL be left out as if an `_` separated them.

#### Scenario: Space between the day and the full time
- **WHEN** `2026/12/20261202 230315.jpg` was captured at 2026-12-02 23:03:15
- **THEN** its normalized name is `20261202-230315.jpg`

## MODIFIED Requirements

### Requirement: A stem that repeats the name date is left out

When a file in a dated zone has an extension and nothing remains of its normalized stem after the matching leading day and time are left out, its normalized name SHALL be the name date as `yyyyMMdd-HHmmss`, the optional `-N` suffix and the original final extension in lower case, without a stem. A file without an extension SHALL keep its stem in that case. Proposals, format fixes and `rename_media_file` SHALL all use this name.

#### Scenario: Stem that repeats the capture date
- **WHEN** `2026/12/20261202_230315.JPG` was captured at 2026-12-02 23:03:15
- **THEN** its normalized name is `20261202-230315.jpg`, it is proposed under that name, and `rename_media_file` accepts that name

#### Scenario: Stem that repeats only the day
- **WHEN** `2026/12/20261202.jpg` was captured at 2026-12-02 23:03:15
- **THEN** its normalized name is `20261202-230315.jpg`

#### Scenario: Short name collides with another file
- **WHEN** `2026/12/20261202-230315.jpg` already exists and `2026/12/20261202_230315.jpg` was captured at 2026-12-02 23:03:15
- **THEN** the normalized name of `20261202_230315.jpg` is `20261202-230315-1.jpg`

#### Scenario: Stem date differs from the capture date
- **WHEN** `2026/12/20261202_230315.jpg` was captured at 2026-12-02 23:03:16
- **THEN** its normalized name is `20261202-230316.20261202_230315.jpg`

#### Scenario: Stem with more than the date
- **WHEN** `2026/12/20261202_230315_001.jpg` or `2026/12/IMG_20261202_230315.jpg` was captured at 2026-12-02 23:03:15
- **THEN** its normalized name keeps what is not a matching leading date: `20261202-230315.001.jpg` or `20261202-230315.IMG_20261202_230315.jpg`

#### Scenario: Name without an extension
- **WHEN** `2026/12/20261202_230315` was captured at 2026-12-02 23:03:15
- **THEN** its normalized name is `20261202-230315.20261202_230315`

#### Scenario: Name renamed under the earlier rule
- **WHEN** the index holds `2026/12/20261202-230315.20261202_230315.jpg`
- **THEN** it is listed as a format fix with the name `20261202-230315.jpg`, and `rename_media_file` accepts that rename

#### Scenario: Short name is left as it is
- **WHEN** the index holds `2026/12/20261202-230315.jpg`
- **THEN** it is not listed in any group, and `rename_media_file` refuses to rename it
