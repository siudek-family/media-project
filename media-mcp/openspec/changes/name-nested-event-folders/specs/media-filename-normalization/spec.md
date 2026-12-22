# Spec Delta

## MODIFIED Requirements

### Requirement: Rename candidates are selected by path

A file SHALL be a rename candidate only if it is in a dated zone (directly in a root-level `yyyy/MM` folder, with a four-digit year and a month from `01` to `12`, or in an event folder at any depth below it) and its name does not start with the date prefix `yyyyMMdd-HHmmss.` or `yyyyMMdd-HHmmss-N.`. Selection SHALL use indexed paths only and SHALL consider only files the index holds.

#### Scenario: Camera file in a month folder is a candidate
- **WHEN** the index holds `2020/05/IMG_1234.JPG`
- **THEN** that file is a rename candidate

#### Scenario: Camera file in an event folder is a candidate
- **WHEN** the index holds `2020/05/event/IMG_4.jpg`
- **THEN** that file is a rename candidate

#### Scenario: Camera file in a deeper folder is a candidate
- **WHEN** the index holds `2020/05/event/day1/IMG_5.jpg`
- **THEN** that file is a rename candidate

#### Scenario: Already normalized names are not candidates
- **WHEN** the index holds `2020/05/20200512-143015.IMG_1234.jpg` or `2020/05/20200512-143015-1.IMG 1234.JPG`
- **THEN** neither file is a rename candidate

#### Scenario: Files outside a root-level month folder are not candidates
- **WHEN** the index holds `Wakacje/2020/05/IMG_1.jpg`, `2020/IMG_2.jpg` or `2020/13/IMG_3.jpg`
- **THEN** none of those files is a rename candidate

#### Scenario: Name with another date format is still a candidate
- **WHEN** the index holds `2020/05/IMG_20200512_143015.jpg`
- **THEN** that file is a rename candidate, and its original stem is kept unchanged in the proposal

### Requirement: Dated folder zones

The dated library SHALL consist of two zones with a date-prefix naming rule: files directly in a root-level `yyyy/MM` folder, and files in a folder at any depth below such a folder (`yyyy/MM/<folder>/…/<file>`), called an event folder. Files directly in a root-level `yyyy` folder SHALL be in a reserved zone with no naming rule yet. All other files SHALL have no naming rule.

#### Scenario: Zone of each path
- **WHEN** the index holds `2003/08/HPIM0225.JPG`, `2003/08/wakacje/HPIM0230.JPG`, `2003/HPIM0001.JPG`, `2003/08/wakacje/dzien1/a.jpg` and `dokumenty/skan 01.PDF`
- **THEN** the first is in the month zone, the third in the reserved zone, the second and fourth in the event zone, and the fifth has no naming rule

#### Scenario: Invalid month folders are not dated
- **WHEN** the index holds `2003/13/a.jpg` or `2003/8/a.jpg`
- **THEN** neither file is in a dated zone

### Requirement: Allowed capture months per folder

A file in the month zone SHALL have an allowed capture month equal to its `yyyy/MM` folder. A file in an event folder SHALL have two allowed capture months: its `yyyy/MM` folder and the following month, where December is followed by January of the next year.

#### Scenario: Month folder allows only its month
- **WHEN** a file in `2003/08` has a capture date in September 2003
- **THEN** its capture month is not allowed

#### Scenario: Event folder allows the next month
- **WHEN** a file in `2003/08/wakacje` has a capture date of 2003-09-03
- **THEN** its capture month is allowed

#### Scenario: Year boundary
- **WHEN** a file in `2006/12/sylwester` has a capture date of 2007-01-01 00:52:57
- **THEN** its capture month is allowed

#### Scenario: Deeper folder takes the months of its yyyy/MM folder
- **WHEN** a file in `2003/08/wakacje/dzien1` has a capture date of 2003-09-03
- **THEN** its capture month is allowed

### Requirement: rename_media_file refuses renames in the reserved zone

`rename_media_file` SHALL refuse every rename whose source is in the reserved zone, with an explicit error saying that no naming rule is defined there yet.

#### Scenario: File directly in a year folder
- **WHEN** a client renames `2003/HPIM0001.JPG` to any name
- **THEN** the rename is refused

#### Scenario: File nested below an event folder
- **WHEN** a client renames `2003/08/wakacje/dzien1/a.jpg` to a name other than its normalized name
- **THEN** the rename is refused
- **AND** a rename to its normalized name succeeds
