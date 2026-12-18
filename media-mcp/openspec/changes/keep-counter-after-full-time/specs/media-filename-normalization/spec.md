# Spec Delta

## MODIFIED Requirements

### Requirement: A counter in parentheses after a matching leading day is kept without the day

When a matching leading day, in either form, or the matching full time after it, is directly followed by one or more digits in parentheses, the normalized name SHALL use the stem without the day, the time and the parentheses, keeping the digits and whatever follows the closing parenthesis. Parentheses that hold anything but digits, or a day or time that does not match, SHALL keep the stem.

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

#### Scenario: Counter after a matching full time
- **WHEN** `2018/08/20180830_082214(0).jpg` was captured at 2018-08-30 08:22:14
- **THEN** its normalized name is `20180830-082214.0.jpg`

#### Scenario: Counter after a full time that differs
- **WHEN** `2018/08/20180830_082214(0).jpg` was captured at 2018-08-30 08:25:00
- **THEN** its normalized name keeps the stem: `20180830-082500.20180830_082214(0).jpg`

### Requirement: A full time after the leading day is left out when it matches

When a leading day is followed by separators and exactly 6 digits, the day, the digits and the separators after them SHALL be left out if the day and the digits as `HHmmss` are within one second of the name date and the digits end at a separator or the end of the stem, or are followed by a counter in parentheses, which is kept alone; otherwise the stem SHALL be kept. A number of any other length SHALL be kept.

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
- **WHEN** `2006/10/20061020_201155 001.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name keeps the stem: `20061020-201154.20061020_201155_001.jpg`

#### Scenario: Space after the separator that follows the time
- **WHEN** `2006/10/20061020_201154_ foo.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name keeps the stem: `20061020-201154.20061020_201154__foo.jpg`

#### Scenario: Shorter number
- **WHEN** `2006/10/20061020_20.jpg`, `2006/10/20061020_2011.jpg` or `2006/10/20061020_0012.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.20.jpg`, `20061020-201154.2011.jpg` or `20061020-201154.0012.jpg`
