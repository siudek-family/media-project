# Spec Delta

## ADDED Requirements

### Requirement: The day and time in a DJI camera name are left out when they match

A stem that is `DJI_`, a day and time `yyyyMMddHHmmss`, `_` and more text SHALL be normalized to that text, when the day and time are from ten seconds before the capture time to three seconds after it. Otherwise the stem SHALL be judged as before.

#### Scenario: Video with a time one second before the capture time
- **WHEN** `2026/03/DJI_20260301143238_0001_D.MP4` was captured at 2026-03-01 14:32:39
- **THEN** its normalized name is `20260301-143239.0001_D.mp4`

#### Scenario: Photo with the same time
- **WHEN** `2026/03/DJI_20260301144447_0002_D.JPG` was captured at 2026-03-01 14:44:47
- **THEN** its normalized name is `20260301-144447.0002_D.jpg`

#### Scenario: Time outside the window
- **WHEN** `2026/03/DJI_20260301143238_0001_D.MP4` was captured at 2026-03-01 14:33:30
- **THEN** its normalized name is `20260301-143330.DJI_20260301143238_0001_D.mp4`
