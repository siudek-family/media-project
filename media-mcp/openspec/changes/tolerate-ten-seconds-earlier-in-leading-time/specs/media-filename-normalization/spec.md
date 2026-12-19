# Spec Delta

## MODIFIED Requirements

### Requirement: A full time after the leading day is left out when it matches

When a leading day is followed by separators and exactly 6 digits, the day, the digits and the separators after them SHALL be left out if the day and the digits as `HHmmss` are from ten seconds before the name date to three seconds after it and the digits end at a separator or the end of the stem; otherwise the stem SHALL be kept. A number of any other length SHALL be kept.

#### Scenario: Full time that matches
- **WHEN** `2006/10/20061020_201154_001.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.001.jpg`

#### Scenario: Full time one second off
- **WHEN** `2006/10/20061020_201155_001.jpg` or `2006/10/20061020_201153_001.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.001.jpg`

#### Scenario: Full time up to three seconds later
- **WHEN** `2006/10/20061020_201157_001.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.001.jpg`

#### Scenario: Full time two seconds earlier
- **WHEN** `2017/04/20170422_085713.jpg` was captured at 2017-04-22 08:57:15
- **THEN** its normalized name is `20170422-085715.jpg`

#### Scenario: Full time up to ten seconds earlier
- **WHEN** `2020/03/20200318_200837.jpg` was captured at 2020-03-18 20:08:40, or `2006/10/20061020_201144_001.jpg` at 2006-10-20 20:11:54
- **THEN** its normalized name is `20200318-200840.jpg` or `20061020-201154.001.jpg`

#### Scenario: Full time one second off across midnight
- **WHEN** `2006/10/20061021_000000_x.jpg` was captured at 2006-10-20 23:59:59
- **THEN** its normalized name is `20061020-235959.x.jpg`

#### Scenario: Full time later across midnight
- **WHEN** `2006/10/20061021_000002_x.jpg` was captured at 2006-10-20 23:59:59
- **THEN** its normalized name is `20061020-235959.x.jpg`

#### Scenario: Full time earlier across midnight
- **WHEN** `2006/10/20061020_235959_x.jpg` was captured at 2006-10-21 00:00:00, or `2006/10/20061020_235955_x.jpg` at 2006-10-21 00:00:05
- **THEN** its normalized name is `20061021-000000.x.jpg` or `20061021-000005.x.jpg`

#### Scenario: Next day without its time
- **WHEN** `2006/10/20061021_x.jpg` or `2006/10/20061021_000003_x.jpg` was captured at 2006-10-20 23:59:59
- **THEN** its normalized name keeps the stem: `20061020-235959.20061021_x.jpg` or `20061020-235959.20061021_000003_x.jpg`

#### Scenario: Full time that differs
- **WHEN** `2006/10/20061020_201158_001.jpg` or `2006/10/20061020_201143_001.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name keeps the stem: `20061020-201154.20061020_201158_001.jpg` or `20061020-201154.20061020_201143_001.jpg`

#### Scenario: Full time without a separator after it
- **WHEN** `2006/10/20061020_201154(0).jpg` or `2006/10/20061020_201155 001.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name keeps the stem: `20061020-201154.20061020_201154(0).jpg` or `20061020-201154.20061020_201155_001.jpg`

#### Scenario: Space after the separator that follows the time
- **WHEN** `2006/10/20061020_201154_ foo.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name keeps the stem: `20061020-201154.20061020_201154__foo.jpg`

#### Scenario: Shorter number
- **WHEN** `2006/10/20061020_20.jpg`, `2006/10/20061020_2011.jpg` or `2006/10/20061020_0012.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.20.jpg`, `20061020-201154.2011.jpg` or `20061020-201154.0012.jpg`
