# Spec Delta

## MODIFIED Requirements

### Requirement: Allowed capture months per folder

A file in the month zone SHALL have an allowed capture month equal to its `yyyy/MM` folder. A file in an event folder SHALL have three allowed capture months: the month before its `yyyy/MM` folder, that month and the following month, where January is preceded by December of the previous year and December is followed by January of the next year.

#### Scenario: Month folder allows only its month
- **WHEN** a file in `2003/08` has a capture date in September 2003
- **THEN** its capture month is not allowed

#### Scenario: Event folder allows the next month
- **WHEN** a file in `2003/08/wakacje` has a capture date of 2003-09-03
- **THEN** its capture month is allowed

#### Scenario: Year boundary
- **WHEN** a file in `2006/12/sylwester` has a capture date of 2007-01-01 00:52:57
- **THEN** its capture month is allowed

#### Scenario: Event folder allows the previous month
- **WHEN** a file in `2022/09/Turcja` has a capture date of 2022-08-31
- **THEN** its capture month is allowed

#### Scenario: Year boundary backwards
- **WHEN** a file in `2007/01/sylwester` has a capture date of 2006-12-31 23:10:00
- **THEN** its capture month is allowed

### Requirement: Files whose capture month contradicts their folder are reported as misplaced

A rename candidate whose capture month is not allowed for its folder SHALL NOT receive a proposed name. It SHALL be reported as misplaced with its relative path and capture date and time, and with the `yyyy/MM` folder that matches its capture date for the month zone or the allowed months for an event folder. A file with a date prefix whose prefix month is not allowed SHALL be reported as misplaced in the same way, with the prefix as its date source and without reading metadata.

#### Scenario: Wrong month folder
- **WHEN** `2020/05/IMG_9.jpg` has a capture date of 2019-03-02 10:00:00
- **THEN** it is in the misplaced list with expected folder `2019/03`
- **AND** it is not in the rename-candidate list

#### Scenario: Event folder outside its two months
- **WHEN** `2003/08/wakacje/IMG_7.jpg` has a capture date of 2003-10-01 09:00:00
- **THEN** it is in the misplaced list with allowed months `2003/07`, `2003/08` and `2003/09`

#### Scenario: Prefixed file in the wrong month
- **WHEN** the index holds `2006/12/20070101-005257.DSCN1853.mov`
- **THEN** it is in the misplaced list with capture time 2007-01-01 00:52:57, expected folder `2007/01` and the file name as date source
