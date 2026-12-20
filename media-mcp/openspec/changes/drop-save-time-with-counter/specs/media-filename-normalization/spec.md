# Spec Delta

## ADDED Requirements

### Requirement: A later save time with a counter after it is left out

A stem that is only a day `yyyyMMdd`, `_`, a time `HHmmss`, `_` and a counter from `01` to `09` SHALL be left out whole when the time is more than three seconds and at most two minutes later than the capture time. The normalized name SHALL then be the capture time with the lowest free `-N` suffix. Otherwise the stem SHALL be judged as before.

#### Scenario: Only version
- **WHEN** `2020/09/20200905_100800_01.jpg` was captured at 2020-09-05 10:07:34 and no other file has that time
- **THEN** its normalized name is `20200905-100734.jpg`

#### Scenario: Next to the original
- **WHEN** `2021/07/20210714_142154_01.jpg` was captured at 2021-07-14 14:21:50 and `20210714-142150.jpg` is in the folder
- **THEN** its normalized name is `20210714-142150-1.jpg`

#### Scenario: Time that repeats the capture time
- **WHEN** `2020/09/20200924_103156_01.jpg` was captured at 2020-09-24 10:31:54
- **THEN** its normalized name is `20200924-103154.01.jpg`

#### Scenario: Time more than two minutes later
- **WHEN** `2020/09/20200905_101000_01.jpg` was captured at 2020-09-05 10:07:34
- **THEN** its normalized name is `20200905-100734.20200905_101000_01.jpg`
