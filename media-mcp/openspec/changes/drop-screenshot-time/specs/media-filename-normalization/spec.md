# Spec Delta

## ADDED Requirements

### Requirement: The time in an Android screenshot name is left out when it matches

A stem that is `Screenshot_`, a day `yyyyMMdd`, `-` or `_`, a time `HHmmss` and optionally `_` and more text SHALL be normalized to `Screenshot` followed by that `_` and text, when the day and time are from fifteen seconds before the capture time to three seconds after it. Otherwise the stem SHALL be judged as before.

#### Scenario: Screenshot with the app
- **WHEN** `2022/10/Screenshot_20221019-090628_Maps.jpg` was captured at 2022-10-19 09:06:39
- **THEN** its normalized name is `20221019-090639.Screenshot_Maps.jpg`

#### Scenario: App name with a space
- **WHEN** `2024/10/Screenshot_20241018_081733_Zepp Life.jpg` was captured at 2024-10-18 08:17:34
- **THEN** its normalized name is `20241018-081734.Screenshot_Zepp_Life.jpg`

#### Scenario: Screenshot without the app
- **WHEN** `2023/05/Screenshot_20230526_103437.jpg` was captured at 2023-05-26 10:34:37
- **THEN** its normalized name is `20230526-103437.Screenshot.jpg`

#### Scenario: Time outside the window
- **WHEN** `2022/10/Screenshot_20221019-000758_Maps.jpg` was captured at 2022-10-19 00:08:14
- **THEN** its normalized name is `20221019-000814.Screenshot_20221019-000758_Maps.jpg`
