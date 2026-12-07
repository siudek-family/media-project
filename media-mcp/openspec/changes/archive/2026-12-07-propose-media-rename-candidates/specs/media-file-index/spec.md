# Spec Delta

## ADDED Requirements

### Requirement: Rename-candidate metadata reads stay outside indexing

Reading embedded date metadata of rename candidates, as defined by the media filename normalization capability, is the only permitted content read on indexed files. It SHALL happen only after indexing has observed those files, outside directory traversal and notification handling, and SHALL NOT delay either.

#### Scenario: Candidate metadata is read outside traversal
- **WHEN** the index holds rename candidates and their embedded date metadata is read
- **THEN** reading happens after those files were indexed, outside directory traversal and notification handling
- **AND** files that are not rename candidates are not opened

#### Scenario: Traversal is unaffected by metadata reading
- **WHEN** a discovery pass or notification handling runs while candidate metadata is being read
- **THEN** indexing activity itself still does not open files for content reads or checksum computation
