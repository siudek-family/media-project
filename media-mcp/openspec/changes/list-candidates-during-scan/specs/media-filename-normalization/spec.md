# Spec Delta

## ADDED Requirements

### Requirement: Candidate lists are available during initial discovery

While the first full pass in this process is running, the server SHALL compute the candidate lists from the files indexed so far and SHALL keep extending them as discovery finds more files, without a tool call. This SHALL include reading capture dates after the rename-candidate list is full, so that misplaced files are found during discovery.

#### Scenario: Proposals before the first pass ends
- **WHEN** the first full pass is still running and has indexed `2006/12/DSCN1835.JPG`, which has a usable capture date in December 2006
- **THEN** a response given before the pass ends lists its proposed name

#### Scenario: Misplaced file before the first pass ends
- **WHEN** the first full pass is still running, more than 20 files already qualify for a proposed name, and a later indexed file has a capture month that contradicts its folder
- **THEN** that file can appear in the misplaced list before the pass ends

#### Scenario: Files found later are added
- **WHEN** a computation over the files found so far has finished and discovery has indexed more qualifying files since
- **THEN** a further computation includes them without waiting for the pass to end

#### Scenario: Listed file is renamed or moved during discovery
- **WHEN** a client applies a proposal from a response given while discovery was running
- **THEN** the rename or move is checked and applied like any other, and later responses no longer list the file under its old path

### Requirement: Lists computed during discovery are provisional

Lists from a computation that started before the first full pass ended SHALL NOT be reported as complete or current. Until a computation that started after that pass ended has finished, the response SHALL keep showing the results found so far by the running computation.

#### Scenario: Computation finishes while discovery runs
- **WHEN** a computation over the files found so far finishes before the first full pass ends
- **THEN** the response contains its lists, reports the state `computing` and no computed revision, and is not marked current

#### Scenario: Partial results continue after a provisional computation
- **WHEN** a provisional computation has finished and the next one is still reading capture dates
- **THEN** responses show the entries found so far by the next one, without waiting for it to finish

#### Scenario: Discovery fails
- **WHEN** indexing stops because of an internal failure during the first full pass
- **THEN** the lists of the files found so far are finished and no longer reported as `computing`, and the response states that they are neither verified nor current

#### Scenario: First complete lists
- **WHEN** the first full pass has succeeded and a computation that started after it finishes with no further index changes
- **THEN** the response reports the state `ready`, the revision the lists were computed from, and that they are current

### Requirement: Discovery and unchanged passes do not abandon a computation

Files found by the first full pass in this process, and a later full pass that changes no record, SHALL NOT abandon a running computation; they SHALL cause another computation after it. The end of the first full pass SHALL abandon a running computation, so that a new one covers all indexed files.

#### Scenario: Discovery does not abandon a computation
- **WHEN** the first full pass indexes more files while a computation is reading capture dates
- **THEN** that computation continues to its end, and another one that includes the new files follows

#### Scenario: Rename during discovery restarts the computation
- **WHEN** a listed file is renamed while the first full pass and a computation are both running
- **THEN** the computation is abandoned, and a new one starts once the renames settle, even though discovery keeps finding files

#### Scenario: Full pass without changes does not abandon a computation
- **WHEN** a full pass other than the first ends without changing any record while a computation is running
- **THEN** that computation continues to its end

#### Scenario: End of the first pass restarts the computation
- **WHEN** the first full pass ends while a computation over a part of the library is running
- **THEN** that computation is abandoned and a new one covers all indexed files

## MODIFIED Requirements

### Requirement: Candidate lists follow index changes

The lists SHALL be recomputed after each full index pass, each light pass that changes the index, and each MCP mutation. Index traversal SHALL NOT wait for metadata reading. A change to a root's index while its lists are being computed SHALL, except for files found by the first full pass, abandon that computation and start a new one from the current index once the changes settle; capture dates already read SHALL NOT be read again for unchanged files.

#### Scenario: Renamed file leaves the list
- **WHEN** a listed candidate is renamed to its proposed name and the index reflects the rename
- **THEN** a later response no longer lists it and the next qualifying file can take its place

#### Scenario: New file appears in the list
- **WHEN** a new qualifying file is added to a month folder and the index reflects it
- **THEN** a later response includes it if it falls within the first 20 in path order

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

The server SHALL expose `get_rename_candidates()` that returns, for the configured root, the rename-candidate list, the misplaced list and the format-fix list, a truncation flag for each, the total number of format fixes, the index revision the lists were computed from and whether they reflect a verified index and the current revision. It SHALL rename nothing and SHALL NOT disclose absolute host paths. It SHALL omit any entry whose relative path the index no longer holds.

#### Scenario: Lists are returned with freshness
- **WHEN** a client calls the tool while the root is verified and its lists are up to date
- **THEN** the response contains the three lists, their truncation flags and the format-fix total, and indicates that they match the current index revision

#### Scenario: Lists while scanning or recomputing
- **WHEN** a client calls the tool while the root is still being scanned or the lists are being recomputed
- **THEN** the response returns the most recent lists, if any, and states that they are not yet current

#### Scenario: Partial results during the first computation
- **WHEN** a client calls the tool while the root's first computation is still examining candidates, whether or not the first full pass has ended
- **THEN** the response returns the lists found so far and states that they are not yet current

#### Scenario: Totals and flags while scanning
- **WHEN** a client calls the tool while the first full pass is still running
- **THEN** the format-fix total and the truncation flags describe only the files examined so far, and the response states that the index is not verified

#### Scenario: Renamed entry is not returned
- **WHEN** a listed file has been renamed or moved and the index reflects it, but the lists have not yet been recomputed
- **THEN** the response does not contain an entry for its old relative path, and the lists stay marked as not current

#### Scenario: Unknown root
- **WHEN** a client still passes a `root_id` argument, as clients written for several roots did
- **THEN** the argument has no effect, the response describes the configured root and contains no root identifier

#### Scenario: Read-only
- **WHEN** the tool is called
- **THEN** no file is renamed, moved or modified
