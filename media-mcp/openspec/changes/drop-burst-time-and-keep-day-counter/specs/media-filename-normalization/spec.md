# Spec Delta

## ADDED Requirements

### Requirement: A burst time that matches is left out

A `BURST` followed by 17 digits, read as `yyyyMMddHHmmss` and milliseconds, with no digit after them, SHALL keep only `BURST` wherever it is in the stem when that day and time are from ten seconds before the name date to three seconds after it; otherwise the stem SHALL keep it.

#### Scenario: Google Camera burst cover
- **WHEN** `2019/07/2019 07-08 Cypr Wakacje/20190801 00100dPORTRAIT_00100_BURST20190801190731812_COVER.jpg` was captured at 2019-08-01 19:07:31
- **THEN** its normalized name is `20190801-190731.00100dPORTRAIT_00100_BURST_COVER.jpg`

#### Scenario: Burst time one second earlier
- **WHEN** `2020/04/00000PORTRAIT_00000_BURST20200423195010987.jpg` was captured at 2020-04-23 19:50:11
- **THEN** its normalized name is `20200423-195011.00000PORTRAIT_00000_BURST.jpg`

#### Scenario: Burst time outside the window
- **WHEN** `2006/10/00000IMG_00000_BURST20061020201158000.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.00000IMG_00000_BURST20061020201158000.jpg`

#### Scenario: Burst time without milliseconds
- **WHEN** `2006/10/IMG_BURST20061020201154.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.IMG_BURST20061020201154.jpg`

### Requirement: A counter after a matching day and a hyphen is kept alone

When a matching leading day is followed by exactly one `-` and digits that end the stem, the stem SHALL become those digits if there are three of them, or one or two that make a number no greater than the day of the name date; otherwise the requirement that keeps a day range applies.

#### Scenario: Three-digit counter
- **WHEN** `2020/05/20200531-003.jpg` was captured at 2020-05-31 16:20:27
- **THEN** its normalized name is `20200531-162027.003.jpg`

#### Scenario: Counter smaller than the day
- **WHEN** `2020/02/20200216-1.JPEG` was captured at 2020-02-16 22:15:38
- **THEN** its normalized name is `20200216-221538.1.jpeg`

#### Scenario: Number greater than the day
- **WHEN** `2006/10/20061020-21.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.20061020-21.jpg`

#### Scenario: Counter followed by more text
- **WHEN** `2006/10/20061020-5_Wycieczka.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.20061020-5_Wycieczka.jpg`

#### Scenario: Day that does not match
- **WHEN** `2021/05/20210523-1.jpg` was captured at 2021-05-22 12:03:55
- **THEN** its normalized name is `20210522-120355.20210523-1.jpg`
