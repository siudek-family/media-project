# Spec Delta

## ADDED Requirements

### Requirement: A stem that repeats the name date is left out

When a file in a dated zone has an extension and its normalized stem is exactly the date and time of its normalized name written as `yyyyMMdd_HHmmss`, its normalized name SHALL be that date and time as `yyyyMMdd-HHmmss`, the optional `-N` suffix and the original final extension in lower case, without the stem. Proposals, format fixes and `rename_media_file` SHALL all use this name.

#### Scenario: Stem that repeats the capture date
- **WHEN** `2026/12/20261202_230315.JPG` was captured at 2026-12-02 23:03:15
- **THEN** its normalized name is `20261202-230315.jpg`, it is proposed under that name, and `rename_media_file` accepts that name

#### Scenario: Short name collides with another file
- **WHEN** `2026/12/20261202-230315.jpg` already exists and `2026/12/20261202_230315.jpg` was captured at 2026-12-02 23:03:15
- **THEN** the normalized name of `20261202_230315.jpg` is `20261202-230315-1.jpg`

#### Scenario: Stem date differs from the capture date
- **WHEN** `2026/12/20261202_230315.jpg` was captured at 2026-12-02 23:03:16
- **THEN** its normalized name is `20261202-230316.20261202_230315.jpg`

#### Scenario: Stem with more than the date
- **WHEN** `2026/12/20261202_230315_001.jpg` or `2026/12/IMG_20261202_230315.jpg` was captured at 2026-12-02 23:03:15
- **THEN** its normalized name keeps the stem: `20261202-230315.20261202_230315_001.jpg` or `20261202-230315.IMG_20261202_230315.jpg`

#### Scenario: Name without an extension
- **WHEN** `2026/12/20261202_230315` was captured at 2026-12-02 23:03:15
- **THEN** its normalized name is `20261202-230315.20261202_230315`

#### Scenario: Name renamed under the earlier rule
- **WHEN** the index holds `2026/12/20261202-230315.20261202_230315.jpg`
- **THEN** it is listed as a format fix with the name `20261202-230315.jpg`, and `rename_media_file` accepts that rename

#### Scenario: Short name is left as it is
- **WHEN** the index holds `2026/12/20261202-230315.jpg`
- **THEN** it is not listed in any group, and `rename_media_file` refuses to rename it
