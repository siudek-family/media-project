## MODIFIED Requirements

### Requirement: A leading day that matches the name date is left out

When the stem starts with the day of the normalized name's date as `yyyyMMdd`, followed by separators or the end of the stem, the normalized name SHALL use the stem without that day and those separators. `_`, `-` and whitespace are separators. This SHALL be repeated while the rest starts with the same day. Any other stem SHALL be kept as it was written, except as the next two requirements allow.

#### Scenario: Day before a camera name
- **WHEN** `2006/10/20061020_DSCN1111.MOV` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.DSCN1111.mov`, it is proposed under that name, and `rename_media_file` accepts that name

#### Scenario: Space after the day
- **WHEN** `2006/10/20061020 Wakacje.jpg`, `2006/10/20061020 - Wakacje.jpg` or `2006/10/20061020 IMG-0101.JPG` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.Wakacje.jpg`, `20061020-201154.Wakacje.jpg` or `20061020-201154.IMG-0101.jpg`, and a file with that name is not listed as a format fix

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

### Requirement: A leading day written as ddMMyyyy is left out when it matches

A leading day written as `ddMMyyyy` SHALL be treated like a leading `yyyyMMdd` day, with the same rules for separators, whitespace, a following time and repetition, when it equals the day of the name date. A `ddMMyyyy` day that differs from the name date SHALL keep the stem.

#### Scenario: Nothing but the day
- **WHEN** `2008/08/04082008.jpg` was captured at 2008-08-04 21:08:38
- **THEN** its normalized name is `20080804-210838.jpg`, it is proposed under that name, and `rename_media_file` accepts that name

#### Scenario: Day before a camera name
- **WHEN** `2008/08/04082008_DSCN1111.jpg` was captured at 2008-08-04 21:08:38
- **THEN** its normalized name is `20080804-210838.DSCN1111.jpg`

#### Scenario: Day differs from the capture date
- **WHEN** `2008/08/04082008.jpg` was captured at 2008-08-05 00:10:00
- **THEN** its normalized name is `20080805-001000.04082008.jpg`

#### Scenario: Space after the day
- **WHEN** `2008/08/04082008 Wakacje.jpg` was captured at 2008-08-04 21:08:38
- **THEN** its normalized name is `20080804-210838.Wakacje.jpg`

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
- **WHEN** `2006/10/20061020_201154(0).jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name keeps the stem: `20061020-201154.20061020_201154(0).jpg`

#### Scenario: Space after the full time
- **WHEN** `2006/10/20061020_201155 001.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.001.jpg`

#### Scenario: Space after the separator that follows the time
- **WHEN** `2006/10/20061020_201154_ foo.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.foo.jpg`

#### Scenario: Shorter number
- **WHEN** `2006/10/20061020_20.jpg`, `2006/10/20061020_2011.jpg` or `2006/10/20061020_0012.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.20.jpg`, `20061020-201154.2011.jpg` or `20061020-201154.0012.jpg`
