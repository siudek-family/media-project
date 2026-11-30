# media-file-index Specification

## Purpose

Maintain a persistent, automatically reconciled in-memory view of eligible files in configured media roots, making collection metadata and its freshness available to MCP clients and future file-oriented operations.

## Requirements

### Requirement: Automatic background indexing

The server SHALL automatically load persisted metadata and recursively discover eligible files in every configured root without requiring a tool call. Filesystem traversal SHALL run outside MCP request handling, and tools SHALL remain available while indexing progresses.

#### Scenario: Initial discovery without a client request
- **WHEN** the server starts with valid configuration and no persisted index
- **THEN** background discovery begins for every configured root without a client invoking a scan
- **AND** eligible records become available incrementally until a successful pass covers the root

#### Scenario: Tools remain available during discovery
- **WHEN** a client requests index status or an existing tool while discovery is in progress
- **THEN** the server handles the request without waiting for discovery of the whole collection
- **AND** index responses explicitly report that discovery is incomplete

### Requirement: Path-based metadata and full in-memory representation

The index SHALL identify records by configured root identifier and relative path, and store filename, size in bytes, and UTC modification time. Once persisted loading completes, every indexed record SHALL be represented in server memory. Automatic indexing SHALL neither read file contents nor calculate checksums.

#### Scenario: Metadata is indexed without reading content
- **WHEN** background discovery encounters an eligible regular file
- **THEN** its relative path, filename, byte size, and UTC modification time are indexed
- **AND** the indexing activity does not open the file for content reads or checksum computation

#### Scenario: Complete persisted state is loaded
- **WHEN** loading of a valid persisted index completes
- **THEN** all records associated with the currently configured roots are available from the in-memory representation
- **AND** verification against the current filesystem continues in the background

### Requirement: Durable restart recovery and root association

Committed index metadata SHALL survive normal shutdown and unexpected process termination. Restored records SHALL remain explicitly unverified until reconciliation succeeds. Records associated with a removed root or a root identifier rebound to a different directory SHALL NOT be served as records of the current collection.

#### Scenario: Restart before reconciliation completes
- **WHEN** the server restarts after committing file metadata
- **THEN** that metadata is restored without requiring a new full filesystem traversal first
- **AND** responses identify it as unverified until the corresponding root has completed reconciliation in this process

#### Scenario: Root identifier points to a different directory
- **WHEN** the server starts using an existing index but a root identifier now refers to a different directory
- **THEN** records from the former directory are not returned for that identifier
- **AND** background discovery builds the new directory's index

### Requirement: Inventory eligibility and filesystem confinement

Indexing SHALL include regular files without extension filtering and exclude directories containing a regular `no_media.json` marker and all their descendants. It SHALL stay within configured roots and never follow symbolic links or reparse points. Rejected paths SHALL be reported without preventing discovery of independent accessible paths.

#### Scenario: Arbitrary extensions remain eligible
- **WHEN** an unmarked directory contains regular files with recognized, unrecognized, or absent extensions
- **THEN** all those regular files are eligible for indexing

#### Scenario: Marker excludes a subtree
- **WHEN** a directory contains a regular `no_media.json` file
- **THEN** neither that directory's files, including the marker, nor its descendants are indexed

#### Scenario: Marker changes eligibility
- **WHEN** a marker is added to or removed from an accessible directory
- **THEN** the next successful reconciliation removes newly excluded records or discovers newly eligible records respectively

#### Scenario: Link or reparse point is encountered
- **WHEN** discovery encounters a symbolic link or reparse point in an otherwise eligible subtree
- **THEN** it does not follow or index that entry
- **AND** it reports the rejection and continues discovering independent accessible paths
- **AND** it does not claim complete successful coverage of the affected root

### Requirement: Ongoing reconciliation of external changes

The server SHALL periodically reconcile every configured root without depending on native filesystem notifications. A successful pass SHALL reflect observable additions, deletions, metadata modifications, file and directory renames, and moves. Stable file identity and operation history SHALL NOT be required; renames and moves SHALL be represented by current paths.

#### Scenario: External file changes converge
- **WHEN** a file is created, modified, deleted, renamed, or moved outside MCP and remains in that state through a successful reconciliation pass
- **THEN** the index reflects its current eligible path and metadata and no longer returns obsolete paths

#### Scenario: External directory rename
- **WHEN** an eligible directory is renamed outside MCP
- **THEN** the next successful reconciliation reflects the current paths of its eligible descendants
- **AND** the former descendant paths are removed

#### Scenario: Changes while the server is stopped
- **WHEN** files change while the server is not running
- **THEN** background reconciliation after restart updates the restored index to match a successful observation of the current filesystem

### Requirement: Incomplete observations do not prove deletion

The server SHALL distinguish successful coverage from inaccessible, rejected, cancelled, or unstable observations. It SHALL retain previously indexed records whose absence has not been established by a successful pass, report degraded coverage, and retry on later passes. Failure in one root SHALL NOT prevent reconciliation of other roots.

#### Scenario: Root becomes unavailable after startup
- **WHEN** a previously indexed root becomes unavailable during a background pass
- **THEN** its previous records are retained and marked as not currently verified
- **AND** status reports the failure and later passes retry
- **AND** other available roots continue to reconcile

#### Scenario: Directory cannot be enumerated
- **WHEN** a background pass encounters a permission or I/O error for part of a root
- **THEN** previously indexed records are not removed merely because they were not observed
- **AND** successfully observed metadata can still be added or updated
- **AND** status does not report a complete successful pass for that root

### Requirement: MCP mutations coordinate with reconciliation

A successful MCP rename or move SHALL promptly update the affected index paths and persistence before reporting unqualified success. Older scan observations SHALL NOT undo that update. Index failures after the filesystem changes SHALL explicitly report partial success and trigger recovery, without retrying or reversing the filesystem operation automatically.

#### Scenario: Successful indexed rename
- **WHEN** an existing rename or move tool successfully changes an eligible file's path and the index update commits
- **THEN** the old path is removed and the eligible destination path is indexed before the tool returns success
- **AND** an overlapping scan cannot restore the old path or delete the newly indexed destination using older observations

#### Scenario: Move changes index eligibility
- **WHEN** a successful MCP move takes a file into an excluded directory or out of one
- **THEN** the index removes the source entry if present and includes the destination only if it is eligible
- **AND** the filesystem tool retains its existing permission to operate on those paths

#### Scenario: Index write fails after a successful filesystem mutation
- **WHEN** a rename or move changes the filesystem but its index update fails
- **THEN** the tool reports that the filesystem operation succeeded but indexing failed
- **AND** the server reports index failure and schedules reconciliation when persistence is usable again
- **AND** it does not repeat or automatically roll back the filesystem operation

### Requirement: Index status exposes completeness and freshness

The server SHALL expose `get_media_index_status(root_id)` with the known record count, current activity, current-process verification state, last successful reconciliation time, and explicit errors. Loading, scanning, verified idle, degraded, and persistence failure states SHALL be distinguishable. Status SHALL NOT disclose configured absolute host paths.

#### Scenario: Loading and scanning are not reported as complete
- **WHEN** persisted loading or a discovery pass is incomplete
- **THEN** status identifies the current activity and currently known count
- **AND** it does not present partial or restored unverified data as a complete verified index

#### Scenario: Successful pass followed by an error
- **WHEN** a root completed an earlier pass but its latest pass fails
- **THEN** status preserves the last successful reconciliation time
- **AND** reports degraded current verification and the latest failure using root identifiers and relative paths rather than absolute host paths

### Requirement: Bounded index listing

The server SHALL expose `list_indexed_media_files(root_id, offset, limit)` as a recursive, paginated view of in-memory records with deterministic relative-path ordering, total count, index revision, and freshness information. It SHALL default to offset 0 and limit 100, accept limits from 1 through 1000, reject invalid inputs explicitly, and avoid filesystem traversal when serving the page.

#### Scenario: Paginated listing during reconciliation
- **WHEN** a client requests a valid page while reconciliation is running
- **THEN** the response contains at most the requested number of records from one coherent in-memory revision
- **AND** includes the total count, revision, and current freshness information
- **AND** does not wait for a full root traversal

#### Scenario: Index changes between pages
- **WHEN** index records change between a client's page requests
- **THEN** the revision changes so the client can detect that the pages do not share a snapshot
- **AND** the server does not promise a frozen snapshot across separate requests

#### Scenario: Invalid or out-of-range request
- **WHEN** a client supplies an unknown root, negative offset, or a limit outside 1 through 1000
- **THEN** the tool reports an explicit validation error

#### Scenario: Valid offset past the last record
- **WHEN** a client requests a valid offset at or beyond the current total count
- **THEN** the response contains an empty record page with the current total count, revision, and freshness information

### Requirement: Compatible configuration and persistence failures

Existing configurations containing only `media_roots` and `catalog_root` SHALL remain valid. Optional index settings SHALL support a persistent database location separate from media and JSON inventory storage and a positive reconciliation interval. Invalid settings and unavailable or corrupt index storage SHALL produce explicit errors rather than an empty success-shaped replacement.

#### Scenario: Existing configuration remains usable
- **WHEN** the server receives a valid existing two-key configuration
- **THEN** it uses documented default index settings without requiring edits to that configuration

#### Scenario: Invalid index configuration
- **WHEN** an index interval is invalid or the database location overlaps media roots or the existing JSON inventory directory
- **THEN** the server reports a configuration error before starting background indexing

#### Scenario: Corrupt or unwritable persistence
- **WHEN** opening, loading, or writing the persistent index fails
- **THEN** the failure is surfaced explicitly through startup error reporting or index status as appropriate
- **AND** existing index storage is not silently deleted or replaced with an empty index

### Requirement: Server-owned lifecycle and existing tool compatibility

Background indexing SHALL run only while the MCP server is running, stop cooperatively on shutdown, and close its persistent storage after its worker stops. Existing filesystem tools SHALL continue validating live paths, preserving confinement, metadata, checksum, JSON inventory, and no-overwrite behavior. Existing startup validation of unavailable media and catalog directories SHALL remain unchanged.

#### Scenario: Shutdown during discovery
- **WHEN** the MCP server shuts down during background discovery
- **THEN** it cancels further scheduled passes, stops discovery cooperatively, and closes persistent storage after worker termination
- **AND** it does not mark the interrupted pass as successfully complete

#### Scenario: Cached record does not authorize a filesystem operation
- **WHEN** a cached path has disappeared or become unsafe and a client invokes an existing filesystem tool
- **THEN** the tool validates the current filesystem and reports the same access failure it would report without the index

#### Scenario: Missing configured directory at startup
- **WHEN** a configured media or catalog directory is unavailable at startup
- **THEN** the server retains its existing fail-fast configuration behavior rather than serving the index in a new offline mode
