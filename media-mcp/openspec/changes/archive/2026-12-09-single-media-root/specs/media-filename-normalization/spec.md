## MODIFIED Requirements

### Requirement: Rename candidate tool

The server SHALL expose `get_rename_candidates()` that returns, for the configured root, the rename-candidate list, the misplaced list and the format-fix list, a truncation flag for each, the total number of format fixes, the index revision the lists were computed from and whether they reflect a verified index and the current revision. It SHALL rename nothing and SHALL NOT disclose absolute host paths. It SHALL omit any entry whose relative path the index no longer holds.

#### Scenario: Lists are returned with freshness
- **WHEN** a client calls the tool while the root is verified and its lists are up to date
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
- **WHEN** a client still passes a `root_id` argument, as clients written for several roots did
- **THEN** the argument has no effect, the response describes the configured root and contains no root identifier

#### Scenario: Read-only
- **WHEN** the tool is called
- **THEN** no file is renamed, moved or modified
