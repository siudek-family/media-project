# Spec Delta

## MODIFIED Requirements

### Requirement: Rename-candidate metadata reads stay outside indexing

Reading embedded date metadata, as defined by the media filename normalization capability, is the only permitted content read on indexed files. It covers rename candidates after indexing has observed them, and the single source file of a `rename_media_file` call that needs its capture date. Both SHALL happen outside directory traversal and notification handling and SHALL NOT delay either.

#### Scenario: Candidate metadata is read outside traversal
- **WHEN** the index holds rename candidates and their embedded date metadata is read
- **THEN** reading happens after those files were indexed, outside directory traversal and notification handling
- **AND** files that are not rename candidates are not opened

#### Scenario: Rename reads one file on demand
- **WHEN** `rename_media_file` needs the capture date of its source and no current cached result exists
- **THEN** only that file's metadata is read, in the tool call, and indexing is not delayed

#### Scenario: Traversal is unaffected by metadata reading
- **WHEN** a discovery pass or notification handling runs while candidate metadata is being read
- **THEN** indexing activity itself still does not open files for content reads or checksum computation
