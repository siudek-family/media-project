# Spec Delta

## ADDED Requirements

### Requirement: A leading Pixel UTC time is converted and left out when it matches

A stem that starts with `yyyyMMdd_HHmmssfff` with no digit after it SHALL be judged as if that part were the UTC time converted to the configured time zone and written `yyyyMMdd_HHmmss`, with a `.` right after it read as `_`. When it then matches, it SHALL be left out as a leading day and full time are; otherwise the stem SHALL be judged as written.

#### Scenario: Pixel photo in winter
- **WHEN** `2021/01/20210113_090544479.jpg` was captured at 2021-01-13 10:05:44 in Europe/Warsaw
- **THEN** its normalized name is `20210113-100544.jpg`

#### Scenario: Night Sight photo
- **WHEN** `2020/12/20201204_190319447.NIGHT.jpg` was captured at 2020-12-04 20:03:19 in Europe/Warsaw
- **THEN** its normalized name is `20201204-200319.NIGHT.jpg`

#### Scenario: Time that does not match after the conversion
- **WHEN** `2006/10/20061020_171154123.jpg` was captured at 2006-10-20 20:11:54 in Europe/Warsaw
- **THEN** its normalized name is `20061020-201154.171154123.jpg`
