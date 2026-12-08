# Spec Delta

## ADDED Requirements

### Requirement: Media kind classification by extension

The server SHALL classify each indexed file into exactly one media kind, `image`, `video`, `audio` or `other`, from its filename extension using a fixed, documented, case-insensitive table. Files without an extension or with an extension not in the table SHALL be `other`. Classification SHALL NOT read file contents and SHALL NOT change which files are indexed.

#### Scenario: Extension case does not matter
- **WHEN** a root contains `a.JPG` and `b.jpg`
- **THEN** both files are classified as `image`

#### Scenario: Unknown and missing extensions
- **WHEN** a root contains `notes.txt`, `README` and `.DS_Store`
- **THEN** all three files are indexed and classified as `other`

#### Scenario: Classification does not filter the index
- **WHEN** a root contains only files classified as `other`
- **THEN** the index record count still includes every eligible file

### Requirement: Media statistics tool

The server SHALL expose `get_media_stats(root_id)` returning, from the in-memory index only, total file count and bytes, media file count and bytes (all kinds except `other`), and file count and bytes per media kind, with every kind always present. The response SHALL include the root's index freshness fields (state, verification, revision, live notifications, last successful reconciliation time, errors) and SHALL NOT traverse the filesystem or disclose absolute host paths.

#### Scenario: Statistics of a verified root
- **WHEN** a verified root contains two `.jpg` files of 10 and 20 bytes, one `.mp4` file of 100 bytes and one `.json` file of 5 bytes
- **THEN** the totals are 4 files and 135 bytes
- **AND** media files are 3 files and 130 bytes
- **AND** per kind, `image` is 2 files and 30 bytes, `video` is 1 file and 100 bytes, `audio` is 0 files and 0 bytes, and `other` is 1 file and 5 bytes

#### Scenario: Statistics while scanning
- **WHEN** a client requests statistics before the first pass of a root has succeeded in this process
- **THEN** the response contains statistics for the records known so far
- **AND** reports the root as scanning and unverified

#### Scenario: Statistics follow index changes
- **WHEN** an indexed file is deleted, resized or renamed to a different extension and the index has applied the change
- **THEN** the next statistics response reflects the change and reports a higher revision

#### Scenario: Unknown root
- **WHEN** a client requests statistics for a root identifier that is not configured
- **THEN** the tool reports an explicit error

### Requirement: Bounded per-extension statistics

The statistics response SHALL include a per-extension breakdown of lowercased extensions, each entry with its media kind, file count and bytes, ordered by descending file count and then by extension. It SHALL contain at most 50 entries; files with remaining extensions SHALL be summarized as one remainder with their distinct extension count, file count and bytes. Files without an extension SHALL be reported under an empty extension.

#### Scenario: Few extensions
- **WHEN** a root contains files with 3 distinct extensions
- **THEN** the breakdown lists all 3 extensions and the remainder reports 0 extensions, 0 files and 0 bytes

#### Scenario: Many extensions
- **WHEN** a root contains files with 60 distinct extensions
- **THEN** the breakdown lists the 50 most frequent extensions
- **AND** the remainder reports 10 extensions and the combined file count and bytes of their files

### Requirement: No file enumeration tools

The server SHALL NOT expose MCP tools that enumerate the files of a root or directory. Tools operating on individual files SHALL accept a known relative path supplied by the client.

#### Scenario: Listing tools are not offered
- **WHEN** a client lists the server's tools
- **THEN** neither `list_media_files` nor `list_indexed_media_files` is offered

## REMOVED Requirements

### Requirement: Bounded index listing

**Reason**: Libraries are too large for listings to be useful to MCP clients, and end users browse media files directly; the server provides aggregate statistics instead.

**Migration**: Use `get_media_stats(root_id)` for collection overview and `get_media_index_status(root_id)` for freshness. Operate on individual files with known relative paths through `get_file_info`, `compute_checksum`, `rename_media_file` and `move_media_file`.
