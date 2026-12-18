# Spec Delta

## ADDED Requirements

### Requirement: Rich is a camera mode

A camera mode name SHALL also be recognized when the mode is `Rich` not followed by a letter, with the same window and the same optional `WP_` prefix as `Selfie`, `Pro` and `Smart`.

#### Scenario: Rich photo
- **WHEN** `2016/10/20161015_20_01_37_Rich.jpg` was captured at 2016-10-15 20:01:38
- **THEN** its normalized name is `20161015-200138.Rich.jpg`

#### Scenario: Phone copy of a Rich photo
- **WHEN** `2016/10/WP_20161016_14_03_56_Rich.jpg` was captured at 2016-10-16 14:03:58
- **THEN** its normalized name is `20161016-140358.Rich.jpg`, with the next free `-N` suffix when that name is taken

#### Scenario: Second version next to the photo and its copy
- **WHEN** `2016/10/20161015_20_01_37_Rich (2).jpg` was captured at 2016-10-15 20:01:38 and the folder holds `20161015-200138.Rich.jpg` and `20161015-200138-1.Rich.jpg`
- **THEN** its normalized name is `20161015-200138-2.Rich.jpg`

#### Scenario: Another word
- **WHEN** `2016/10/20161015_20_01_37_Richer.jpg` was captured at 2016-10-15 20:01:38
- **THEN** its normalized name is `20161015-200138.20_01_37_Richer.jpg`
