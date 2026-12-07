# media-filename-normalization Specification

## Purpose

Identify media files in dated `yyyy/MM` folders that lack a normalized date-based filename, propose that name from embedded capture metadata, and flag files whose capture date contradicts their folder, without renaming anything.

## Requirements

### Requirement: Rename candidates are selected by path

A file SHALL be a rename candidate only if its root-relative path is exactly `yyyy/MM/<name>`, with a four-digit year and a month from `01` to `12`, and its name does not start with the normalized prefix `yyyyMMdd-hhmmss.` or `yyyyMMdd-hhmmss-N.`. Selection SHALL use indexed paths only and SHALL consider only files the index holds.

#### Scenario: Camera file in a month folder is a candidate
- **WHEN** the index holds `2020/05/IMG_1234.JPG`
- **THEN** that file is a rename candidate

#### Scenario: Already normalized names are not candidates
- **WHEN** the index holds `2020/05/20200512-143015.IMG_1234.jpg` or `2020/05/20200512-143015-1.IMG_1234.jpg`
- **THEN** neither file is a rename candidate

#### Scenario: Files outside a root-level month folder are not candidates
- **WHEN** the index holds `Wakacje/2020/05/IMG_1.jpg`, `2020/IMG_2.jpg`, `2020/13/IMG_3.jpg` or `2020/05/event/IMG_4.jpg`
- **THEN** none of those files is a rename candidate

#### Scenario: Name with another date format is still a candidate
- **WHEN** the index holds `2020/05/IMG_20200512_143015.jpg`
- **THEN** that file is a rename candidate, and its original name is kept unchanged in the proposal

### Requirement: Capture date comes from embedded metadata with ordered fallbacks

The capture date SHALL be taken from the first usable tag in this order: EXIF `DateTimeOriginal`, QuickTime Keys `CreationDate`, EXIF `CreateDate`, then as fallbacks QuickTime `CreateDate`, QuickTime `MediaCreateDate`, H.264 `DateTimeOriginal`, XMP `DateCreated` and PNG `CreationTime`. Filesystem dates SHALL NOT be used. A file without a usable tag SHALL appear in neither list.

#### Scenario: Primary tag wins over fallbacks
- **WHEN** a candidate has both EXIF `DateTimeOriginal` and XMP `DateCreated` with different values
- **THEN** the capture date is taken from EXIF `DateTimeOriginal`

#### Scenario: Fallback used when primary tags are absent
- **WHEN** a candidate video has no EXIF or Keys date tags but has QuickTime `MediaCreateDate`
- **THEN** the capture date is derived from QuickTime `MediaCreateDate`

#### Scenario: Zero or malformed dates are ignored
- **WHEN** a tag holds `0000:00:00 00:00:00` or a value that is not a valid date and time
- **THEN** that tag is skipped and the next tag in order is tried

#### Scenario: No usable date
- **WHEN** a candidate has no usable date tag, for example an image whose metadata a messaging app stripped
- **THEN** the file appears in neither the rename-candidate list nor the misplaced list

### Requirement: Capture time is expressed in local time

The capture date and time SHALL be local wall-clock time. Values without an offset or with an explicit offset SHALL be used as written. QuickTime `CreateDate` and `MediaCreateDate`, which are stored in UTC, SHALL be converted to the configured time zone.

#### Scenario: Tag with an explicit offset
- **WHEN** Keys `CreationDate` is `2020:05:12 14:30:15+02:00`
- **THEN** the capture time is 2020-05-12 14:30:15

#### Scenario: UTC video time is converted
- **WHEN** the configured time zone is `Europe/Warsaw` and the capture date comes from QuickTime `CreateDate` `2020:05:12 12:30:15`
- **THEN** the capture time is 2020-05-12 14:30:15

#### Scenario: Conversion crosses a month boundary
- **WHEN** a QuickTime UTC time of `2020:05:31 23:30:00` is converted to `Europe/Warsaw`
- **THEN** the capture month is June 2020

### Requirement: Proposed name format

The proposed name SHALL be the capture time as `yyyyMMdd-HHmmss` (24-hour), a dot and the original name with its final extension in lower case. If that name already exists in the folder or is proposed for another file there, the proposal SHALL use the lowest `-N` suffix after the time (`yyyyMMdd-HHmmss-N.`) that makes it unique.

#### Scenario: Name and extension case
- **WHEN** `2020/05/IMG_1234.JPG` was captured at 2020-05-12 14:30:15
- **THEN** the proposed name is `20200512-143015.IMG_1234.jpg`

#### Scenario: Collision with an existing file
- **WHEN** `2020/05/20200512-143015.IMG_1234.jpg` already exists and `2020/05/IMG_1234.JPG` was captured at 2020-05-12 14:30:15
- **THEN** the proposed name is `20200512-143015-1.IMG_1234.jpg`

### Requirement: Files whose capture month contradicts their folder are reported as misplaced

A candidate whose capture year and month differ from its `yyyy/MM` folder SHALL NOT receive a proposed name. It SHALL be reported as misplaced with its relative path, capture date and time, and the `yyyy/MM` folder that matches its capture date.

#### Scenario: Wrong month folder
- **WHEN** `2020/05/IMG_9.jpg` has a capture date of 2019-03-02 10:00:00
- **THEN** it is in the misplaced list with expected folder `2019/03`
- **AND** it is not in the rename-candidate list

### Requirement: Bounded, deterministic candidate lists

Candidates SHALL be examined in ascending relative-path order. Each list SHALL hold at most the first 10 qualifying files in that order and SHALL be marked truncated when an 11th qualifying file exists. Examination MAY stop once both lists are truncated; the response SHALL NOT report a total count of qualifying files.

#### Scenario: More than ten qualifying files
- **WHEN** a root has 50 files that qualify for a proposed name
- **THEN** the rename-candidate list holds the 10 with the lowest relative paths
- **AND** the response indicates that the list was truncated

#### Scenario: Stable lists without changes
- **WHEN** two recomputations run with no filesystem changes between them
- **THEN** both produce the same lists in the same order

### Requirement: Candidate lists follow index changes

The lists SHALL be recomputed after each full index pass and after index changes applied from change notifications or MCP mutations. Metadata reading SHALL NOT delay index traversal or notification handling.

#### Scenario: Renamed file leaves the list
- **WHEN** a listed candidate is renamed to its proposed name and the index reflects the rename
- **THEN** a later response no longer lists it and the next qualifying file can take its place

#### Scenario: New file appears in the list
- **WHEN** a new qualifying file is added to a month folder and the index reflects it
- **THEN** a later response includes it if it falls within the first 10 in path order

### Requirement: Rename candidate tool

The server SHALL expose `get_rename_candidates(root_id)` that returns the rename-candidate list, the misplaced list, a truncation flag for each, the index revision the lists were computed from and whether they reflect a verified index and the current revision. It SHALL rename nothing and SHALL NOT disclose absolute host paths.

#### Scenario: Lists are returned with freshness
- **WHEN** a client calls the tool for a verified root whose lists are up to date
- **THEN** the response contains both lists, their truncation flags, and indicates that they match the current index revision

#### Scenario: Lists while scanning or recomputing
- **WHEN** a client calls the tool while the root is still being scanned or the lists are being recomputed
- **THEN** the response returns the most recent lists, if any, and states that they are not yet current

#### Scenario: Partial results during the first computation
- **WHEN** a client calls the tool while the root's first computation is still examining candidates
- **THEN** the response returns the lists found so far and states that they are not yet current

#### Scenario: Unknown root
- **WHEN** a client supplies an unknown root identifier
- **THEN** the tool reports an explicit validation error

#### Scenario: Read-only
- **WHEN** the tool is called
- **THEN** no file is renamed, moved or modified

### Requirement: Metadata reading stays safe and bounded

Metadata SHALL be read only for candidates, only from regular files inside the root after the same link and confinement checks that existing tools apply, and never written. Results SHALL be cached in memory per file by size and modification time and SHALL NOT be persisted. If exiftool is unavailable, the tool SHALL report an explicit error while the rest of the server keeps working.

#### Scenario: Unchanged file is not read again
- **WHEN** lists are recomputed and a candidate's size and modification time are unchanged since its metadata was read
- **THEN** its metadata is not read again

#### Scenario: Candidate became a link
- **WHEN** a candidate path is a symbolic link or reparse point when its metadata would be read
- **THEN** its metadata is not read and it appears in neither list

#### Scenario: exiftool missing
- **WHEN** exiftool cannot be started
- **THEN** `get_rename_candidates` reports that metadata reading is unavailable
- **AND** indexing and all other tools keep working

### Requirement: Time zone configuration

The configuration SHALL accept an optional top-level `timezone` with an IANA time zone name, defaulting to `Europe/Warsaw`. Existing configurations without it SHALL remain valid. An unknown time zone or a non-string value SHALL produce a configuration error before background indexing starts.

#### Scenario: Default time zone
- **WHEN** the configuration has no `timezone` key
- **THEN** UTC capture times are converted to `Europe/Warsaw`

#### Scenario: Invalid time zone
- **WHEN** `timezone` is `"Mars/Olympus"` or a number
- **THEN** the server reports a configuration error before starting background indexing
