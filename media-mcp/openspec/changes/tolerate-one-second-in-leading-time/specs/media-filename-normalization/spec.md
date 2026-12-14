# Spec Delta

## MODIFIED Requirements

### Requirement: A full time after the leading day is left out when it matches

When a leading day is followed by separators and exactly 6 digits, the day, the digits and the separators after them SHALL be left out if the day and the digits as `HHmmss` are within one second of the name date and the digits end at a separator or the end of the stem; otherwise the stem SHALL be kept. A number of any other length SHALL be kept.

#### Scenario: Full time that matches
- **WHEN** `2006/10/20061020_201154_001.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.001.jpg`

#### Scenario: Full time one second off
- **WHEN** `2006/10/20061020_201155_001.jpg` or `2006/10/20061020_201153_001.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.001.jpg`

#### Scenario: Full time one second off across midnight
- **WHEN** `2006/10/20061021_000000_x.jpg` was captured at 2006-10-20 23:59:59
- **THEN** its normalized name is `20061020-235959.x.jpg`

#### Scenario: Next day without its time
- **WHEN** `2006/10/20061021_x.jpg` or `2006/10/20061021_000001_x.jpg` was captured at 2006-10-20 23:59:59
- **THEN** its normalized name keeps the stem: `20061020-235959.20061021_x.jpg` or `20061020-235959.20061021_000001_x.jpg`

#### Scenario: Full time that differs
- **WHEN** `2006/10/20061020_201156_001.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.20061020_201156_001.jpg`

#### Scenario: Full time without a separator after it
- **WHEN** `2006/10/20061020_201154(0).jpg` or `2006/10/20061020_201155 001.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name keeps the stem: `20061020-201154.20061020_201154(0).jpg` or `20061020-201154.20061020_201155_001.jpg`

#### Scenario: Space after the separator that follows the time
- **WHEN** `2006/10/20061020_201154_ foo.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name keeps the stem: `20061020-201154.20061020_201154__foo.jpg`

#### Scenario: Shorter number
- **WHEN** `2006/10/20061020_20.jpg`, `2006/10/20061020_2011.jpg` or `2006/10/20061020_0012.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.20.jpg`, `20061020-201154.2011.jpg` or `20061020-201154.0012.jpg`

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
- **WHEN** `2026/12/20261202_230315.jpg` was captured at 2026-12-02 23:03:17
- **THEN** its normalized name is `20261202-230317.20261202_230315.jpg`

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

### Requirement: A leading date and time written as yyyy-MM-dd HH.mm.ss is left out when it matches

A stem that starts with a date and time written as `yyyy-MM-dd`, one run of whitespace or `_`, and `HH.mm.ss` SHALL be judged as if that part were written `yyyyMMdd_HHmmss`, under the rules for a leading day and a full time after it, including the one-second tolerance. When the stem is kept, it SHALL be kept as it was written.

#### Scenario: Nothing but the matching date and time
- **WHEN** `2010/08/2010-08-28 17.59.38.jpg` was captured at 2010-08-28 17:59:38
- **THEN** its normalized name is `20100828-175938.jpg`, it is proposed under that name, and `rename_media_file` accepts that name

#### Scenario: Matching date and time before a camera name
- **WHEN** `2010/08/2010-08-28 17.59.38_DSCN1111.jpg` was captured at 2010-08-28 17:59:38
- **THEN** its normalized name is `20100828-175938.DSCN1111.jpg`

#### Scenario: Time one second off
- **WHEN** `2010/08/2010-08-27 17.19.26.jpg` was captured at 2010-08-27 17:19:25
- **THEN** its normalized name is `20100827-171925.jpg`

#### Scenario: Time differs by two seconds
- **WHEN** `2010/08/2010-08-27 17.19.27.jpg` was captured at 2010-08-27 17:19:25
- **THEN** its normalized name keeps the stem: `20100827-171925.2010-08-27_17.19.27.jpg`

#### Scenario: Day differs from the capture date
- **WHEN** `2010/08/2010-08-28 17.59.38.jpg` was captured at 2010-08-29 00:10:00
- **THEN** its normalized name keeps the stem: `20100829-001000.2010-08-28_17.59.38.jpg`

#### Scenario: Date without a time
- **WHEN** `2010/08/2010-08-28.jpg` or `2010/08/2010-08-28 Wakacje.jpg` was captured at 2010-08-28 17:59:38
- **THEN** its normalized name keeps the stem: `20100828-175938.2010-08-28.jpg` or `20100828-175938.2010-08-28_Wakacje.jpg`

#### Scenario: Name renamed with the long stem
- **WHEN** the index holds `2010/08/20100828-175938.2010-08-28_17.59.38.jpg` or `2010/08/20100827-171925.2010-08-27_17.19.26.jpg`
- **THEN** it is listed as a format fix with the name `20100828-175938.jpg` or `20100827-171925.jpg`, and `rename_media_file` accepts that rename
