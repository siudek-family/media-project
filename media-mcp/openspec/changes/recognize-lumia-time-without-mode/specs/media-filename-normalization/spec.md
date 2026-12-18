# Spec Delta

## ADDED Requirements

### Requirement: A Lumia Camera time without a mode is left out in the camera mode window

A stem that is only a day `yyyyMMdd`, `_` and a time `HH_mm_ss` SHALL be left out when that day and time is from four seconds before the capture time to 120 seconds after it. Otherwise the stem SHALL be judged as before.

#### Scenario: Photo without a mode
- **WHEN** `2016/12/20161203_14_29_48.jpg` was captured at 2016-12-03 14:29:51
- **THEN** its normalized name is `20161203-142951.jpg`

#### Scenario: Outside the window
- **WHEN** `2016/12/20161203_14_29_46.jpg` was captured at 2016-12-03 14:29:51
- **THEN** its normalized name is `20161203-142951.14_29_46.jpg`

#### Scenario: More text after the time
- **WHEN** `2016/12/20161203_14_29_48_x.jpg` was captured at 2016-12-03 14:29:51
- **THEN** its normalized name is `20161203-142951.14_29_48_x.jpg`

#### Scenario: Copy of a photo without a mode
- **WHEN** `2016/12/20161203_14_29_48 1.jpg` was captured at 2016-12-03 14:29:51
- **THEN** its normalized name keeps the stem: `20161203-142951.20161203_14_29_48_1.jpg`
