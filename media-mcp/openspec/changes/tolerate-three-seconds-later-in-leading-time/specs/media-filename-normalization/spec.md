## MODIFIED Requirements

### Requirement: A full time after the leading day is left out when it matches

When a leading day is followed by separators and exactly 6 digits, the day, the digits and the separators after them SHALL be left out if the day and the digits as `HHmmss` are from one second before the name date to three seconds after it and the digits end at a separator or the end of the stem; otherwise the stem SHALL be kept. A number of any other length SHALL be kept.

#### Scenario: Full time that matches
- **WHEN** `2006/10/20061020_201154_001.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.001.jpg`

#### Scenario: Full time one second off
- **WHEN** `2006/10/20061020_201155_001.jpg` or `2006/10/20061020_201153_001.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.001.jpg`

#### Scenario: Full time up to three seconds later
- **WHEN** `2006/10/20061020_201157_001.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.001.jpg`

#### Scenario: Full time one second off across midnight
- **WHEN** `2006/10/20061021_000000_x.jpg` was captured at 2006-10-20 23:59:59
- **THEN** its normalized name is `20061020-235959.x.jpg`

#### Scenario: Full time later across midnight
- **WHEN** `2006/10/20061021_000002_x.jpg` was captured at 2006-10-20 23:59:59
- **THEN** its normalized name is `20061020-235959.x.jpg`

#### Scenario: Full time earlier across midnight
- **WHEN** `2006/10/20061020_235959_x.jpg` was captured at 2006-10-21 00:00:00
- **THEN** its normalized name is `20061021-000000.x.jpg`

#### Scenario: Next day without its time
- **WHEN** `2006/10/20061021_x.jpg` or `2006/10/20061021_000003_x.jpg` was captured at 2006-10-20 23:59:59
- **THEN** its normalized name keeps the stem: `20061020-235959.20061021_x.jpg` or `20061020-235959.20061021_000003_x.jpg`

#### Scenario: Full time that differs
- **WHEN** `2006/10/20061020_201158_001.jpg` or `2006/10/20061020_201152_001.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name keeps the stem: `20061020-201154.20061020_201158_001.jpg` or `20061020-201154.20061020_201152_001.jpg`

#### Scenario: Full time without a separator after it
- **WHEN** `2006/10/20061020_201154(0).jpg` or `2006/10/20061020_201155 001.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name keeps the stem: `20061020-201154.20061020_201154(0).jpg` or `20061020-201154.20061020_201155_001.jpg`

#### Scenario: Space after the separator that follows the time
- **WHEN** `2006/10/20061020_201154_ foo.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name keeps the stem: `20061020-201154.20061020_201154__foo.jpg`

#### Scenario: Shorter number
- **WHEN** `2006/10/20061020_20.jpg`, `2006/10/20061020_2011.jpg` or `2006/10/20061020_0012.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.20.jpg`, `20061020-201154.2011.jpg` or `20061020-201154.0012.jpg`

### Requirement: A leading date and time written by a phone camera or recorder is left out when it matches

A stem that starts with `IMG_yyyyMMdd_HHmmss`, `VID_yyyyMMdd_HHmmss` or `data-yyyy-M-d-H-m-s` (one or two digits per field after the year), with no digit after the seconds, SHALL be judged as if that part were `yyyyMMdd_HHmmss`, including its tolerance of one second before to three seconds after. A matching date SHALL be left out with the word before it; a kept stem SHALL stay as written.

#### Scenario: Android camera name that matches
- **WHEN** `2011/11/IMG_20111116_230041.jpg` was captured at 2011-11-16 23:00:40
- **THEN** its normalized name is `20111116-230040.jpg`, it is proposed under that name, and `rename_media_file` accepts that name

#### Scenario: Android camera name with more after the time
- **WHEN** `2011/11/IMG_20111116_230040_HDR.jpg` was captured at 2011-11-16 23:00:40
- **THEN** its normalized name is `20111116-230040.HDR.jpg`

#### Scenario: Android camera name two seconds off
- **WHEN** `2011/11/IMG_20111116_230048.jpg` or `2011/11/IMG_20111116_230049.jpg` was captured at 2011-11-16 23:00:46
- **THEN** its normalized name is `20111116-230046.jpg`

#### Scenario: Android camera name four seconds later
- **WHEN** `2011/11/IMG_20111116_230050.jpg` was captured at 2011-11-16 23:00:46
- **THEN** its normalized name keeps the stem: `20111116-230046.IMG_20111116_230050.jpg`

#### Scenario: Android camera name with a day alone
- **WHEN** `2011/11/IMG_20111116.jpg` was captured at 2011-11-16 23:00:40
- **THEN** its normalized name keeps the stem: `20111116-230040.IMG_20111116.jpg`

#### Scenario: Recorder name without leading zeros
- **WHEN** `2011/11/data-2011-11-6-17-50-58.3gp` was captured at 2011-11-06 17:50:59
- **THEN** its normalized name is `20111106-175059.3gp`

#### Scenario: Recorder name two seconds earlier
- **WHEN** `2011/11/data-2011-11-6-17-50-57.3gp` was captured at 2011-11-06 17:50:59
- **THEN** its normalized name keeps the stem: `20111106-175059.data-2011-11-6-17-50-57.3gp`

#### Scenario: Recorder name with seconds followed by a digit
- **WHEN** `2011/11/data-2011-11-6-17-50-588.3gp` was captured at 2011-11-06 17:50:58
- **THEN** its normalized name keeps the stem: `20111106-175058.data-2011-11-6-17-50-588.3gp`

#### Scenario: Name renamed with the long stem
- **WHEN** the index holds `2011/11/20111116-230040.IMG_20111116_230041.jpg` or `2011/11/20111106-175059.data-2011-11-6-17-50-58.3gp`
- **THEN** it is listed as a format fix with the name `20111116-230040.jpg` or `20111106-175059.3gp`, and `rename_media_file` accepts that rename

### Requirement: A leading date and time written as yyyy-MM-dd HH.mm.ss is left out when it matches

A stem that starts with a date and time written as `yyyy-MM-dd`, one run of whitespace or `_`, and `HH.mm.ss`, with no digit right after the seconds, SHALL be judged as if that part were written `yyyyMMdd_HHmmss`, under the rules for a leading day and a full time after it, including the tolerance of one second before to three seconds after. When the stem is kept, it SHALL be kept as it was written.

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
- **WHEN** `2010/08/2010-08-27 17.19.27.jpg` or `2010/08/2010-08-27 17.19.28.jpg` was captured at 2010-08-27 17:19:25
- **THEN** its normalized name is `20100827-171925.jpg`, since two or three seconds later is within the tolerance

#### Scenario: Time four seconds later or two seconds earlier
- **WHEN** `2010/08/2010-08-27 17.19.29.jpg` or `2010/08/2010-08-27 17.19.23.jpg` was captured at 2010-08-27 17:19:25
- **THEN** its normalized name keeps the stem: `20100827-171925.2010-08-27_17.19.29.jpg` or `20100827-171925.2010-08-27_17.19.23.jpg`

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
