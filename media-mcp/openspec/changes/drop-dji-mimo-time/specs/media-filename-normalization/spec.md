# Spec Delta

## ADDED Requirements

### Requirement: The day and time in a DJI Mimo name are left out when they match

A stem that is `dji_mimo_`, a day `yyyyMMdd`, `_`, a time `HHmmss`, `_` and more text SHALL be normalized to that text, when the day and time are from ten seconds before the capture time to three seconds after it. Otherwise the stem SHALL be judged as before.

#### Scenario: Photo with the same time
- **WHEN** `2025/05/dji_mimo_20250531_190116_0_1748714238879_photo.jpg` was captured at 2025-05-31 19:01:16
- **THEN** its normalized name is `20250531-190116.0_1748714238879_photo.jpg`

#### Scenario: Name time one second later than the capture time
- **WHEN** `2025/06/dji_mimo_20250622_131454_0_1750596595662_photo.jpg` was captured at 2025-06-22 13:14:53
- **THEN** its normalized name is `20250622-131453.0_1750596595662_photo.jpg`

#### Scenario: Time outside the window
- **WHEN** `2025/06/dji_mimo_20250622_131454_0_1_photo.jpg` was captured at 2025-06-22 13:15:05
- **THEN** its normalized name is `20250622-131505.dji_mimo_20250622_131454_0_1_photo.jpg`
