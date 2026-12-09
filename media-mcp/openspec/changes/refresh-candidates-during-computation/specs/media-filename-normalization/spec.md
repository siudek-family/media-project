# Spec Delta

## MODIFIED Requirements

### Requirement: Candidate lists follow index changes

The lists SHALL be recomputed after each full index pass, after each light pass that changes the index, and after index changes applied from MCP mutations. Metadata reading SHALL NOT delay index traversal. A change to a root's index while its lists are being computed SHALL abandon that computation and start a new one from the current index once the changes settle; capture dates already read SHALL NOT be read again for unchanged files.

#### Scenario: Renamed file leaves the list
- **WHEN** a listed candidate is renamed to its proposed name and the index reflects the rename
- **THEN** a later response no longer lists it and the next qualifying file can take its place

#### Scenario: New file appears in the list
- **WHEN** a new qualifying file is added to a month folder and the index reflects it
- **THEN** a later response includes it if it falls within the first 10 in path order

#### Scenario: File found by a light pass
- **WHEN** a light pass adds a qualifying file to the index
- **THEN** the lists are recomputed after the index change settles, without waiting for a full pass

#### Scenario: Renames during the first computation
- **WHEN** the root's first computation is still examining files and the user renames all ten listed candidates to their proposed names
- **THEN** once the renames settle, a new computation starts from the current index, and a later response lists the next qualifying files in path order without waiting for the first computation to examine every file

#### Scenario: Restarted computation reuses read dates
- **WHEN** a computation is abandoned because the index changed and a new one starts
- **THEN** files whose size and modification time are unchanged and whose capture date was already read are not read again

### Requirement: Rename candidate tool

The server SHALL expose `get_rename_candidates(root_id)` that returns the rename-candidate list, the misplaced list and the format-fix list, a truncation flag for each, the total number of format fixes, the index revision the lists were computed from and whether they reflect a verified index and the current revision. It SHALL rename nothing and SHALL NOT disclose absolute host paths. It SHALL omit any entry whose relative path the index no longer holds.

#### Scenario: Lists are returned with freshness
- **WHEN** a client calls the tool for a verified root whose lists are up to date
- **THEN** the response contains the three lists, their truncation flags and the format-fix total, and indicates that they match the current index revision

#### Scenario: Lists while scanning or recomputing
- **WHEN** a client calls the tool while the root is still being scanned or the lists are being recomputed
- **THEN** the response returns the most recent lists, if any, and states that they are not yet current

#### Scenario: Partial results during the first computation
- **WHEN** a client calls the tool while the root's first computation is still examining candidates
- **THEN** the response returns the lists found so far and states that they are not yet current

#### Scenario: Renamed entry is not returned
- **WHEN** a listed file has been renamed or moved and the index reflects it, but the lists have not yet been recomputed
- **THEN** the response does not contain an entry for its old relative path, and the lists stay marked as not current

#### Scenario: Unknown root
- **WHEN** a client supplies an unknown root identifier
- **THEN** the tool reports an explicit validation error

#### Scenario: Read-only
- **WHEN** the tool is called
- **THEN** no file is renamed, moved or modified
