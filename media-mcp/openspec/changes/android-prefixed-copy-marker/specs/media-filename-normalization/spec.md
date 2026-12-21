# Spec Delta

## ADDED Requirements

### Requirement: A copy marker after a prefixed full time is left out with it

A stem that is only `IMG_` or `VID_`, a day `yyyyMMdd`, `_` and a time `HHmmss` that repeats the capture time, followed by a copy marker, SHALL be left out whole, as the same stem without the prefix is. A copy marker is a number of one or two digits without a leading zero after whitespace, the same number in parentheses after whitespace, or the same number after `_` or `~`. The normalized name SHALL then be the capture time with the lowest free `-N` suffix. Otherwise the stem SHALL be judged as before.

#### Scenario: Android photo copy next to the original
- **WHEN** `2023/06/Cypr Asia/IMG_20230608_121610_1.jpg` was captured at 2023-06-08 12:16:10 and `20230608-121610.jpg` is in the folder
- **THEN** its normalized name is `20230608-121610-1.jpg`

#### Scenario: Capture time a second after the name
- **WHEN** `2023/06/Cypr Asia/IMG_20230607_082901_1.jpg` was captured at 2023-06-07 08:29:02 and `20230607-082901.jpg` is in the folder
- **THEN** its normalized name is `20230607-082902.jpg` or the next free `-N` form of it

#### Scenario: Android video copy next to the original
- **WHEN** `2023/06/Cypr Asia/VID_20230612_053228 1.mp4` was captured at 2023-06-12 05:32:28 and `20230612-053228.mp4` is in the folder
- **THEN** its normalized name is `20230612-053228-1.mp4`

#### Scenario: Counter with a leading zero
- **WHEN** `IMG_20230608_121610_01.jpg` was captured at 2023-06-08 12:16:10
- **THEN** its normalized name is `20230608-121610.01.jpg`

#### Scenario: Time outside the window
- **WHEN** `IMG_20230608_121610_1.jpg` was captured at 2023-06-08 12:17:40
- **THEN** its normalized name is `20230608-121740.IMG_20230608_121610_1.jpg`
