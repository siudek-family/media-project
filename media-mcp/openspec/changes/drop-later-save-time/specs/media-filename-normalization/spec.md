# Spec Delta

## ADDED Requirements

### Requirement: A later save time as the whole stem is left out

A stem that is only a day `yyyyMMdd`, `_` or whitespace, and a time `HHmmss` SHALL be left out when that day and time is more than three seconds after the capture time. The normalized name SHALL then be the capture time with the lowest free `-N` suffix. Otherwise the stem SHALL be judged as before.

#### Scenario: Copy saved next to the original
- **WHEN** `2017/10/20171025_181755.jpg` was captured at 2017-10-25 18:17:10 and `20171025-181710.jpg` is in the folder
- **THEN** its normalized name is `20171025-181710-1.jpg`

#### Scenario: Only version saved later
- **WHEN** `2017/12/20171218_152951.jpeg` was captured at 2017-12-18 15:29:33 and no other file has that time
- **THEN** its normalized name is `20171218-152933.jpeg`

#### Scenario: Earlier time
- **WHEN** `2017/12/20171218_152930.jpg` was captured at 2017-12-18 15:29:33
- **THEN** its normalized name is `20171218-152933.20171218_152930.jpg`

#### Scenario: More text after the time
- **WHEN** `2017/12/20171218_152951_x.jpg` was captured at 2017-12-18 15:29:33
- **THEN** its normalized name is `20171218-152933.20171218_152951_x.jpg`

#### Scenario: Already renamed copy
- **WHEN** `2017/10/20171025-181710.20171025_181755.jpg` and `2017/10/20171025-181710.jpg` are in the library
- **THEN** the first is a format fix to `20171025-181710-1.jpg`
