# Spec Delta

## MODIFIED Requirements

### Requirement: Bounded, deterministic candidate lists

Files SHALL be examined in ascending relative-path order. The rename-candidate, misplaced and format-fix lists SHALL each hold at most the first 100 qualifying files in that order and SHALL each be marked truncated when a 101st qualifying file exists. Examination of metadata MAY stop once the rename-candidate and misplaced lists are both truncated; the response SHALL NOT report a total count for those two lists. The format-fix list SHALL report its total count.

#### Scenario: More than twenty qualifying files
- **WHEN** a root has 130 files that qualify for a proposed name
- **THEN** the rename-candidate list holds the 100 with the lowest relative paths
- **AND** the response indicates that the list was truncated

#### Scenario: Stable lists without changes
- **WHEN** two recomputations run with no filesystem changes between them
- **THEN** both produce the same lists in the same order

### Requirement: Candidate lists follow index changes

The lists SHALL be recomputed after each full index pass, each light pass that changes the index, and each MCP mutation. Index traversal SHALL NOT wait for metadata reading. A change to a root's index while its lists are being computed SHALL, except for files found by the first full pass, abandon that computation and start a new one from the current index once the changes settle; capture dates already read SHALL NOT be read again for unchanged files.

#### Scenario: Renamed file leaves the list
- **WHEN** a listed candidate is renamed to its proposed name and the index reflects the rename
- **THEN** a later response no longer lists it and the next qualifying file can take its place

#### Scenario: New file appears in the list
- **WHEN** a new qualifying file is added to a month folder and the index reflects it
- **THEN** a later response includes it if it falls within the first 100 in path order

#### Scenario: File found by a light pass
- **WHEN** a light pass adds a qualifying file to the index
- **THEN** the lists are recomputed after the index change settles, without waiting for a full pass

#### Scenario: Renames during the first computation
- **WHEN** the root's first computation is still examining files and the user renames all ten listed candidates to their proposed names
- **THEN** once the renames settle, a new computation starts from the current index, and a later response lists the next qualifying files in path order without waiting for the first computation to examine every file

#### Scenario: Restarted computation reuses read dates
- **WHEN** a computation is abandoned because the index changed and a new one starts
- **THEN** files whose size and modification time are unchanged and whose capture date was already read are not read again

### Requirement: Files with a date prefix that are not normalized are listed as format fixes

A file in a dated zone whose name has a date prefix followed by a stem and an extension, whose name differs from its normalized name, and whose prefix month is allowed for its folder SHALL be listed as a format fix with its relative path and normalized name. Format fixes SHALL be found from indexed paths alone, without reading file contents. The response SHALL report the total number of format fixes in the root.

#### Scenario: Prefixed name with spaces
- **WHEN** the index holds `2006/10/20061019-082240.Obraz 002.jpg`
- **THEN** it is listed as a format fix with the name `20061019-082240.Obraz_002.jpg`

#### Scenario: Already normalized name
- **WHEN** the index holds `2003/08/20030825-155628.HPIM0225.jpg` and no other file in the folder has a name differing only in case
- **THEN** it is not listed in any group

#### Scenario: Only a word after the prefix
- **WHEN** the index holds `2020/05/20200501-120000.JPG` or `2020/05/20200512-230000.README`
- **THEN** neither is listed as a format fix, and `rename_media_file` refuses to rename them

#### Scenario: Two fixes in one folder
- **WHEN** the index holds `2020/05/20200501-120000-1.a b.jpg` and `2020/05/20200501-120000.a b.jpg`
- **THEN** their format fixes are `20200501-120000.a_b.jpg` and `20200501-120000-1.a_b.jpg`, and no format fix or rename proposal in a folder repeats another's name

#### Scenario: Total count
- **WHEN** a root has 113 format fixes
- **THEN** the format-fix list holds the first 100 in path order, is marked truncated, and the total is 113

### Requirement: Candidate lists are available during initial discovery

While the first full pass in this process is running, the server SHALL compute the candidate lists from the files indexed so far and SHALL keep extending them as discovery finds more files, without a tool call. This SHALL include reading capture dates after the rename-candidate list is full, so that misplaced files are found during discovery.

#### Scenario: Proposals before the first pass ends
- **WHEN** the first full pass is still running and has indexed `2006/12/DSCN1835.JPG`, which has a usable capture date in December 2006
- **THEN** a response given before the pass ends lists its proposed name

#### Scenario: Misplaced file before the first pass ends
- **WHEN** the first full pass is still running, more than 100 files already qualify for a proposed name, and a later indexed file has a capture month that contradicts its folder
- **THEN** that file can appear in the misplaced list before the pass ends

#### Scenario: Files found later are added
- **WHEN** a computation over the files found so far has finished and discovery has indexed more qualifying files since
- **THEN** a further computation includes them without waiting for the pass to end

#### Scenario: Listed file is renamed or moved during discovery
- **WHEN** a client applies a proposal from a response given while discovery was running
- **THEN** the rename or move is checked and applied like any other, and later responses no longer list the file under its old path

