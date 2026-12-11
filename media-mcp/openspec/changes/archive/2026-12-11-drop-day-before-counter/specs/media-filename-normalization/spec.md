# Spec Delta

## MODIFIED Requirements

### Requirement: A leading day that matches the name date is left out

When the stem starts with the day of the normalized name's date as `yyyyMMdd`, followed by separators or the end of the stem, the normalized name SHALL use the stem without that day and those separators. Only `_` and `-` are separators; whitespace next to the day SHALL keep the stem, judged before whitespace is replaced by `_`. This SHALL be repeated while the rest starts with the same day. Any other stem SHALL be kept, except as the next two requirements allow.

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

## ADDED Requirements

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
- **THEN** its normalized name keeps the stem: `20080804-210838.04082008_Wakacje.jpg`

### Requirement: A counter in parentheses after a matching leading day is kept without the day

When a matching leading day, in either form, is directly followed by one or more digits in parentheses, the normalized name SHALL use the stem without the day and the parentheses, keeping the digits and whatever follows the closing parenthesis. Parentheses that hold anything but digits, or a day that does not match, SHALL keep the stem.

#### Scenario: Counter after a yyyyMMdd day
- **WHEN** `2008/08/20080805(002).jpg` was captured at 2008-08-05 18:15:58
- **THEN** its normalized name is `20080805-181558.002.jpg`, it is proposed under that name, and `rename_media_file` accepts that name

#### Scenario: Counter after a ddMMyyyy day
- **WHEN** `2008/08/04082008(002).jpg` was captured at 2008-08-04 21:09:07
- **THEN** its normalized name is `20080804-210907.002.jpg`

#### Scenario: Text after the counter
- **WHEN** `2008/08/20080805(002)_plaza.jpg` was captured at 2008-08-05 18:15:58
- **THEN** its normalized name is `20080805-181558.002_plaza.jpg`

#### Scenario: Parentheses without a number
- **WHEN** `2008/08/20080805(kopia).jpg` was captured at 2008-08-05 18:15:58
- **THEN** its normalized name keeps the stem: `20080805-181558.20080805(kopia).jpg`

#### Scenario: Counter after a day that differs
- **WHEN** `2008/08/20080805(002).jpg` was captured at 2008-08-06 00:10:00
- **THEN** its normalized name keeps the stem: `20080806-001000.20080805(002).jpg`

#### Scenario: Name renamed with a day before a counter
- **WHEN** the index holds `2008/08/20080805-181558.20080805(002).jpg`
- **THEN** it is listed as a format fix with the name `20080805-181558.002.jpg`, and `rename_media_file` accepts that rename

#### Scenario: Result is stable
- **WHEN** the index holds `2008/08/20080805-181558.002.jpg`
- **THEN** it is not listed in any group
