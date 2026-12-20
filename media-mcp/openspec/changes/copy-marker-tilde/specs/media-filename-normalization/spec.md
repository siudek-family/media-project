# Spec Delta

## MODIFIED Requirements

### Requirement: A copy marker after a matching full time is left out with it

A stem that is only a day `yyyyMMdd`, `_` and a time `HHmmss` that repeats the capture time, followed by a copy marker, SHALL be left out whole. A copy marker is a number of one or two digits without a leading zero after whitespace, the same number in parentheses after whitespace, or the same number after `_` or `~`. The normalized name SHALL then be the capture time with the lowest free `-N` suffix. Otherwise the stem SHALL be judged as before.

#### Scenario: Copy next to the original
- **WHEN** `2021/08/20210818_145545 1.jpg` was captured at 2021-08-18 14:55:50 and `20210818-145550.jpg` is in the folder
- **THEN** its normalized name is `20210818-145550-1.jpg`

#### Scenario: Samsung second photo in the same second
- **WHEN** `2021/10/20211010_154130_1.jpg` was captured at 2021-10-10 15:41:32 and `20211010-154132.jpg` is in the folder
- **THEN** its normalized name is `20211010-154132-1.jpg`

#### Scenario: Google Photos edited copy next to the original
- **WHEN** `2020/01/20200122_171706~2.jpg` was captured at 2020-01-22 17:17:06 and `20200122-171706.jpg` is in the folder
- **THEN** its normalized name is `20200122-171706-1.jpg`

#### Scenario: Only version
- **WHEN** `2020/08/20200801_112818~2.jpg` was captured at 2020-08-01 11:28:20 and no other file has that time
- **THEN** its normalized name is `20200801-112820.jpg`

#### Scenario: Counter with a leading zero
- **WHEN** `2006/10/20061020_201154 001.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.001.jpg`

#### Scenario: Time outside the window
- **WHEN** `2021/12/20211205_154825 1.jpg` was captured at 2021-12-05 15:48:36
- **THEN** its normalized name is `20211205-154836.20211205_154825_1.jpg`
