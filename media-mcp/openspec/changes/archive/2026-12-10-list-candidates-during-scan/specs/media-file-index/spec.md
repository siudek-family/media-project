# Spec Delta

## ADDED Requirements

### Requirement: Discovery visits folders in path order

A full pass SHALL visit the subfolders of each folder in ascending relative-path order, each with everything below it before the next, regardless of the order in which the filesystem lists them.

#### Scenario: Earlier folders are indexed first
- **WHEN** the first full pass is running over a library with the folders `2006/12`, `2007/01` and `2017/09`
- **THEN** the files in `2006/12` are indexed before those in `2007/01`, and those before the files in `2017/09`

#### Scenario: Filesystem lists folders in another order
- **WHEN** the filesystem lists `2017` before `2006`
- **THEN** the pass still visits `2006` first

## MODIFIED Requirements

### Requirement: Rename-candidate metadata reads stay outside indexing

Reading embedded date metadata, as defined by the media filename normalization capability, is the only permitted content read on indexed files. It covers rename candidates after indexing has observed them, and the single source file of a `rename_media_file` call that needs its capture date. Both SHALL happen outside directory traversal, and traversal SHALL NOT wait for them. They MAY run while a pass is running, the first one included, and share the storage with it.

#### Scenario: Candidate metadata is read outside traversal
- **WHEN** the index holds rename candidates and their embedded date metadata is read
- **THEN** reading happens after those files were indexed, outside directory traversal
- **AND** files that are not rename candidates are not opened

#### Scenario: Rename reads one file on demand
- **WHEN** `rename_media_file` needs the capture date of its source and no current cached result exists
- **THEN** only that file's metadata is read, in the tool call, and indexing does not wait for it

#### Scenario: Traversal is unaffected by metadata reading
- **WHEN** a discovery or reconciliation pass runs while candidate metadata is being read
- **THEN** indexing activity itself still does not open files for content reads or checksum computation

#### Scenario: Stalled metadata read does not stop discovery
- **WHEN** a metadata read takes very long during the first full pass
- **THEN** the pass continues to index files and can end before the read does
