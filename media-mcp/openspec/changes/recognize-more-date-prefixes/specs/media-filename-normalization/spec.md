# Spec Delta

## ADDED Requirements

### Requirement: A leading date and time written as yyyy-MM-dd HH.mm.ss is left out when it matches

A stem that starts with a date and time written as `yyyy-MM-dd`, one run of whitespace or `_`, and `HH.mm.ss` SHALL be judged as if that part were written `yyyyMMdd_HHmmss`, under the rules for a leading day and a full time after it. When the stem is kept, it SHALL be kept as it was written.

#### Scenario: Nothing but the matching date and time
- **WHEN** `2010/08/2010-08-28 17.59.38.jpg` was captured at 2010-08-28 17:59:38
- **THEN** its normalized name is `20100828-175938.jpg`, it is proposed under that name, and `rename_media_file` accepts that name

#### Scenario: Matching date and time before a camera name
- **WHEN** `2010/08/2010-08-28 17.59.38_DSCN1111.jpg` was captured at 2010-08-28 17:59:38
- **THEN** its normalized name is `20100828-175938.DSCN1111.jpg`

#### Scenario: Time differs by one second
- **WHEN** `2010/08/2010-08-27 17.19.26.jpg` was captured at 2010-08-27 17:19:25
- **THEN** its normalized name keeps the stem: `20100827-171925.2010-08-27_17.19.26.jpg`

#### Scenario: Day differs from the capture date
- **WHEN** `2010/08/2010-08-28 17.59.38.jpg` was captured at 2010-08-29 00:10:00
- **THEN** its normalized name keeps the stem: `20100829-001000.2010-08-28_17.59.38.jpg`

#### Scenario: Date without a time
- **WHEN** `2010/08/2010-08-28.jpg` or `2010/08/2010-08-28 Wakacje.jpg` was captured at 2010-08-28 17:59:38
- **THEN** its normalized name keeps the stem: `20100828-175938.2010-08-28.jpg` or `20100828-175938.2010-08-28_Wakacje.jpg`

#### Scenario: Name renamed with the long stem
- **WHEN** the index holds `2010/08/20100828-175938.2010-08-28_17.59.38.jpg`
- **THEN** it is listed as a format fix with the name `20100828-175938.jpg`, and `rename_media_file` accepts that rename

### Requirement: A number after a dot that ends a matching leading day is kept as a counter

When a matching leading day, in either form, is directly followed by a `.` and one or more digits that end the stem, the normalized name SHALL use those digits as the stem, without the day and the dot. A dot followed by anything else, or a day that does not match, SHALL keep the stem.

#### Scenario: Counter after a dot
- **WHEN** `2010/08/20100826.2.JPG` was captured at 2010-08-26 18:35:04
- **THEN** its normalized name is `20100826-183504.2.jpg`, it is proposed under that name, and `rename_media_file` accepts that name

#### Scenario: Counter after a ddMMyyyy day
- **WHEN** `2010/08/26082010.3.jpg` was captured at 2010-08-26 18:34:55
- **THEN** its normalized name is `20100826-183455.3.jpg`

#### Scenario: Text after the dot
- **WHEN** `2010/08/20100826.DSCN1111.jpg` or `2010/08/20100826.2_kopia.jpg` was captured at 2010-08-26 18:35:04
- **THEN** its normalized name keeps the stem: `20100826-183504.20100826.DSCN1111.jpg` or `20100826-183504.20100826.2_kopia.jpg`

#### Scenario: Counter after a day that differs
- **WHEN** `2010/08/20100826.2.jpg` was captured at 2010-08-27 00:10:00
- **THEN** its normalized name keeps the stem: `20100827-001000.20100826.2.jpg`

#### Scenario: Name renamed with a day before a dot counter
- **WHEN** the index holds `2010/08/20100826-183504.20100826.2.jpg`
- **THEN** it is listed as a format fix with the name `20100826-183504.2.jpg`, and `rename_media_file` accepts that rename

#### Scenario: Result is stable
- **WHEN** the index holds `2010/08/20100826-183504.2.jpg`
- **THEN** it is not listed in any group
