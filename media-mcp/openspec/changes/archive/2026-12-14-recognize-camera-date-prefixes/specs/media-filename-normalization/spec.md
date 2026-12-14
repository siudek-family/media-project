# Spec Delta

## ADDED Requirements

### Requirement: A leading date and time written by a phone camera or recorder is left out when it matches

A stem that starts with `IMG_yyyyMMdd_HHmmss`, `VID_yyyyMMdd_HHmmss` or `data-yyyy-M-d-H-m-s` (one or two digits per field after the year), with no digit after the seconds, SHALL be judged as if that part were `yyyyMMdd_HHmmss`, including the one-second tolerance. A matching date SHALL be left out with the word before it; a kept stem SHALL stay as written.

#### Scenario: Android camera name that matches
- **WHEN** `2011/11/IMG_20111116_230041.jpg` was captured at 2011-11-16 23:00:40
- **THEN** its normalized name is `20111116-230040.jpg`, it is proposed under that name, and `rename_media_file` accepts that name

#### Scenario: Android camera name with more after the time
- **WHEN** `2011/11/IMG_20111116_230040_HDR.jpg` was captured at 2011-11-16 23:00:40
- **THEN** its normalized name is `20111116-230040.HDR.jpg`

#### Scenario: Android camera name two seconds off
- **WHEN** `2011/11/IMG_20111116_230048.jpg` was captured at 2011-11-16 23:00:46
- **THEN** its normalized name keeps the stem: `20111116-230046.IMG_20111116_230048.jpg`

#### Scenario: Android camera name with a day alone
- **WHEN** `2011/11/IMG_20111116.jpg` was captured at 2011-11-16 23:00:40
- **THEN** its normalized name keeps the stem: `20111116-230040.IMG_20111116.jpg`

#### Scenario: Recorder name without leading zeros
- **WHEN** `2011/11/data-2011-11-6-17-50-58.3gp` was captured at 2011-11-06 17:50:59
- **THEN** its normalized name is `20111106-175059.3gp`

#### Scenario: Recorder name with seconds followed by a digit
- **WHEN** `2011/11/data-2011-11-6-17-50-588.3gp` was captured at 2011-11-06 17:50:58
- **THEN** its normalized name keeps the stem: `20111106-175058.data-2011-11-6-17-50-588.3gp`

#### Scenario: Name renamed with the long stem
- **WHEN** the index holds `2011/11/20111116-230040.IMG_20111116_230041.jpg` or `2011/11/20111106-175059.data-2011-11-6-17-50-58.3gp`
- **THEN** it is listed as a format fix with the name `20111116-230040.jpg` or `20111106-175059.3gp`, and `rename_media_file` accepts that rename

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
- **WHEN** `2026/12/20261202_230315.jpg` was captured at 2026-12-02 23:03:17
- **THEN** its normalized name is `20261202-230317.20261202_230315.jpg`

#### Scenario: Stem with more than the date
- **WHEN** `2026/12/20261202_230315_001.jpg` or `2026/12/Foto_20261202_230315.jpg` was captured at 2026-12-02 23:03:15
- **THEN** its normalized name keeps what is not a matching leading date: `20261202-230315.001.jpg` or `20261202-230315.Foto_20261202_230315.jpg`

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

A stem that starts with a date and time written as `yyyy-MM-dd`, one run of whitespace or `_`, and `HH.mm.ss`, with no digit right after the seconds, SHALL be judged as if that part were written `yyyyMMdd_HHmmss`, under the rules for a leading day and a full time after it, including the one-second tolerance. When the stem is kept, it SHALL be kept as it was written.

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

#### Scenario: Seconds followed by a digit
- **WHEN** `2010/08/2010-08-28 17.59.385.jpg` was captured at 2010-08-28 17:59:38
- **THEN** its normalized name keeps the stem: `20100828-175938.2010-08-28_17.59.385.jpg`
