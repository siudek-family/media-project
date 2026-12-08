# Spec Delta

## REMOVED Requirements

### Requirement: Live change notifications

**Reason**: On the deployed mount (a Windows drive bind-mounted through WSL2), changes made in Windows produce no native notifications, while installing recursive watches blocks the index worker for minutes. Notifications never delivered the changes that matter.

**Migration**: External changes are reflected by the next successful periodic reconciliation. Clients that need fresher data lower `index.reconcile_interval_seconds`; MCP renames and moves still update the index before they return.

### Requirement: Notification failures fall back to periodic reconciliation

**Reason**: Without notifications there is nothing to fail over from; periodic reconciliation is the only source of external changes.

**Migration**: None needed. The `notifications_unavailable` diagnostic is no longer reported.

### Requirement: Index status exposes completeness, freshness and live notification state

**Reason**: Status no longer reports live notification state, because notifications are removed; the requirement is replaced by "Index status exposes completeness and freshness".

**Migration**: **BREAKING** for MCP clients: `get_media_index_status` and `get_media_stats` no longer return `live_notifications`. Clients read `state`, `verified` and `last_successful_reconciliation_at` for freshness.

## ADDED Requirements

### Requirement: Index status exposes completeness and freshness

The server SHALL expose `get_media_index_status(root_id)` with the known record count, current activity, current-process verification state, last successful reconciliation time in this process, and explicit errors. Scanning, reconciling, verified idle, degraded, and error states SHALL be distinguishable. Status SHALL NOT disclose configured absolute host paths.

#### Scenario: Scanning is not reported as complete
- **WHEN** a discovery pass is incomplete and no pass has succeeded for the root in this process
- **THEN** status identifies the current activity and currently known count
- **AND** reports the root as unverified with no last successful reconciliation time

#### Scenario: Successful pass followed by an error
- **WHEN** a root completed an earlier pass but its latest pass fails
- **THEN** status preserves the last successful reconciliation time
- **AND** reports degraded current verification and the latest failure using root identifiers and relative paths rather than absolute host paths

#### Scenario: No live notification state
- **WHEN** a client requests status for a root
- **THEN** the response contains no live notification field

## MODIFIED Requirements

### Requirement: Path-based metadata held only in memory

The index SHALL identify records by configured root identifier and relative path, and store filename, size in bytes, and UTC modification time. Every indexed record SHALL be held only in server memory and SHALL NOT be written to persistent storage. Automatic indexing SHALL neither read file contents nor calculate checksums.

#### Scenario: Metadata is indexed without reading content
- **WHEN** background discovery or reconciliation encounters an eligible regular file
- **THEN** its relative path, filename, byte size, and UTC modification time are indexed
- **AND** the indexing activity does not open the file for content reads or checksum computation

#### Scenario: Index state is not persisted
- **WHEN** the server indexes files and later stops
- **THEN** it has created no index database or other persistent index state

### Requirement: Ongoing reconciliation of external changes

The server SHALL periodically reconcile every configured root by full traversal; this is the only way changes made outside MCP reach the index. A successful pass SHALL reflect observable additions, deletions, metadata modifications, file and directory renames, and moves. The server SHALL NOT subscribe to filesystem change notifications. Stable file identity and operation history SHALL NOT be required; renames and moves SHALL be represented by current paths.

#### Scenario: External file changes converge
- **WHEN** a file is created, modified, deleted, renamed, or moved outside MCP and remains in that state through a successful reconciliation pass
- **THEN** the index reflects its current eligible path and metadata and no longer returns obsolete paths

#### Scenario: External directory rename
- **WHEN** an eligible directory is renamed outside MCP
- **THEN** the next successful reconciliation reflects the current paths of its eligible descendants
- **AND** the former descendant paths are removed

#### Scenario: Changes missed by notifications converge
- **WHEN** a change produces no notification, for example on a mount that does not deliver them
- **THEN** the next successful periodic reconciliation reflects the change

#### Scenario: External changes wait for the next pass
- **WHEN** a file changes outside MCP between two reconciliation passes
- **THEN** the index does not reflect the change before the next successful pass that observes it
- **AND** that pass reflects the change

#### Scenario: Changes while the server is stopped
- **WHEN** files change while the server is not running
- **THEN** the discovery pass after restart builds the index from the current filesystem, so those changes are reflected once it succeeds

### Requirement: MCP mutations coordinate with reconciliation

A successful MCP rename or move SHALL promptly update the affected in-memory index paths before reporting unqualified success. Older scan observations SHALL NOT undo that update. Index failures after the filesystem changes SHALL explicitly report partial success and trigger recovery, without retrying or reversing the filesystem operation automatically.

#### Scenario: Successful indexed rename
- **WHEN** an existing rename or move tool successfully changes an eligible file's path and the index update is applied
- **THEN** the old path is removed and the eligible destination path is indexed before the tool returns success
- **AND** an overlapping scan cannot restore the old path or delete the newly indexed destination using older observations

#### Scenario: Move changes index eligibility
- **WHEN** a successful MCP move takes a file into an excluded directory or out of one
- **THEN** the index removes the source entry if present and includes the destination only if it is eligible
- **AND** the filesystem tool retains its existing permission to operate on those paths

#### Scenario: Index write fails after a successful filesystem mutation
- **WHEN** a rename or move changes the filesystem but its index update fails, for example because the destination cannot be observed or the index worker is unavailable
- **THEN** the tool reports that the filesystem operation succeeded but indexing failed
- **AND** the server reports index failure and schedules reconciliation
- **AND** it does not repeat or automatically roll back the filesystem operation

### Requirement: Reconciliation interval runs after each full cycle

The periodic reconciliation interval SHALL be measured from the end of the previous full cycle, so a cycle that takes longer than the interval is not followed immediately by another. Prompt reconciliations requested outside the periodic schedule SHALL NOT wait for the interval.

#### Scenario: Long pass is followed by an idle interval
- **WHEN** a full reconciliation cycle takes longer than the configured reconciliation interval and succeeds
- **THEN** status reports the root as ready and verified for the configured interval before the next periodic cycle begins

#### Scenario: Prompt reconciliation is not delayed by the interval
- **WHEN** a prompt reconciliation of a root is requested, for example after an index failure following an MCP mutation
- **THEN** the root is reconciled without waiting for the periodic interval

### Requirement: Media statistics tool

The server SHALL expose `get_media_stats(root_id)` returning, from the in-memory index only, total file count and bytes, media file count and bytes (all kinds except `other`), and file count and bytes per media kind, with every kind always present. The response SHALL include the root's index freshness fields (state, verification, revision, last successful reconciliation time, errors) and SHALL NOT traverse the filesystem or disclose absolute host paths.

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

### Requirement: Server-owned lifecycle and existing tool compatibility

Background indexing SHALL run only while the MCP server is running and stop cooperatively on shutdown. Existing filesystem tools SHALL continue validating live paths, preserving confinement, metadata, checksum, JSON inventory, and no-overwrite behavior. Existing startup validation of unavailable media and catalog directories SHALL remain unchanged.

#### Scenario: Shutdown during discovery
- **WHEN** the MCP server shuts down during background discovery
- **THEN** it cancels further scheduled passes and stops discovery cooperatively
- **AND** it does not mark the interrupted pass as successfully complete

#### Scenario: Cached record does not authorize a filesystem operation
- **WHEN** a cached path has disappeared or become unsafe and a client invokes an existing filesystem tool
- **THEN** the tool validates the current filesystem and reports the same access failure it would report without the index

#### Scenario: Missing configured directory at startup
- **WHEN** a configured media or catalog directory is unavailable at startup
- **THEN** the server retains its existing fail-fast configuration behavior rather than serving the index in a new offline mode

### Requirement: Rename-candidate metadata reads stay outside indexing

Reading embedded date metadata, as defined by the media filename normalization capability, is the only permitted content read on indexed files. It covers rename candidates after indexing has observed them, and the single source file of a `rename_media_file` call that needs its capture date. Both SHALL happen outside directory traversal and SHALL NOT delay it.

#### Scenario: Candidate metadata is read outside traversal
- **WHEN** the index holds rename candidates and their embedded date metadata is read
- **THEN** reading happens after those files were indexed, outside directory traversal
- **AND** files that are not rename candidates are not opened

#### Scenario: Rename reads one file on demand
- **WHEN** `rename_media_file` needs the capture date of its source and no current cached result exists
- **THEN** only that file's metadata is read, in the tool call, and indexing is not delayed

#### Scenario: Traversal is unaffected by metadata reading
- **WHEN** a discovery or reconciliation pass runs while candidate metadata is being read
- **THEN** indexing activity itself still does not open files for content reads or checksum computation
