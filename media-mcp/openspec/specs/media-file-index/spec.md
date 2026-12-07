# media-file-index Specification

## Purpose

Maintain a persistent, automatically reconciled in-memory view of eligible files in configured media roots, making collection metadata and its freshness available to MCP clients and future file-oriented operations.

## Requirements

### Requirement: Automatic background indexing

On every start the server SHALL automatically discover eligible files in every configured root recursively, building the index from an empty in-memory state without requiring a tool call. Filesystem traversal SHALL run outside MCP request handling, and tools SHALL remain available while indexing progresses.

#### Scenario: Initial discovery without a client request
- **WHEN** the server starts with valid configuration
- **THEN** background discovery begins for every configured root without a client invoking a scan
- **AND** eligible records become available incrementally until a successful pass covers the root

#### Scenario: Restart rebuilds the index
- **WHEN** the server restarts
- **THEN** no index records from the previous process are served
- **AND** status reports each root as scanning and unverified, with the records discovered so far, until its first successful pass in this process

#### Scenario: Tools remain available during discovery
- **WHEN** a client requests index status or an existing tool while discovery is in progress
- **THEN** the server handles the request without waiting for discovery of the whole collection
- **AND** index responses explicitly report that discovery is incomplete

### Requirement: Path-based metadata held only in memory

The index SHALL identify records by configured root identifier and relative path, and store filename, size in bytes, and UTC modification time. Every indexed record SHALL be held only in server memory and SHALL NOT be written to persistent storage. Automatic indexing SHALL neither read file contents nor calculate checksums.

#### Scenario: Metadata is indexed without reading content
- **WHEN** background discovery or a change notification encounters an eligible regular file
- **THEN** its relative path, filename, byte size, and UTC modification time are indexed
- **AND** the indexing activity does not open the file for content reads or checksum computation

#### Scenario: Index state is not persisted
- **WHEN** the server indexes files and later stops
- **THEN** it has created no index database or other persistent index state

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

In addition to change notifications, the server SHALL periodically reconcile every configured root by full traversal. A successful pass SHALL reflect observable additions, deletions, metadata modifications, file and directory renames, and moves, including changes whose notifications were missed. Stable file identity and operation history SHALL NOT be required; renames and moves SHALL be represented by current paths.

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

#### Scenario: Changes while the server is stopped
- **WHEN** files change while the server is not running
- **THEN** the discovery pass after restart builds the index from the current filesystem, so those changes are reflected once it succeeds

### Requirement: Live change notifications

While the server runs, it SHALL subscribe to native filesystem change notifications for every configured root and promptly re-observe the affected paths. Notified changes SHALL be applied to the in-memory index under the same eligibility, confinement and link rules as discovery, without waiting for the next periodic pass. Notifications SHALL serve only as hints: the index SHALL reflect the live filesystem state, not the event contents.

#### Scenario: External file change is reflected promptly
- **WHEN** notifications are active for a root and a file in it is created, modified, deleted, renamed or moved outside MCP
- **THEN** the index reflects the file's current eligible path and metadata within a few seconds, without waiting for the periodic reconciliation interval
- **AND** the index revision changes

#### Scenario: External directory rename or deletion is reflected promptly
- **WHEN** notifications are active and an eligible directory is renamed, moved or deleted outside MCP
- **THEN** the former descendant paths are removed and any eligible descendants at the new location are indexed without waiting for the periodic interval

#### Scenario: Marker added or removed
- **WHEN** notifications are active and a `no_media.json` marker is added to or removed from a directory
- **THEN** records in that directory's subtree are removed or discovered respectively, without waiting for the periodic interval

#### Scenario: Notification for an unsafe or ineligible path
- **WHEN** a notification refers to a symbolic link, a reparse point, a path inside an excluded subtree, or a path outside the configured root
- **THEN** the server does not follow or index it and does not expose its absolute path

#### Scenario: Notification races with an MCP mutation
- **WHEN** a notification for a path arrives around the time an MCP rename or move of that path is acknowledged
- **THEN** the index converges to the live filesystem state of the source and destination paths

### Requirement: Notification failures fall back to periodic reconciliation

If notifications cannot be established for a root, are lost, or overflow, the server SHALL continue to serve that root and keep it correct through periodic reconciliation. It SHALL report the reduced freshness explicitly. After a notification overflow it SHALL request a prompt full reconciliation of the affected root.

#### Scenario: Notifications unavailable for a mount
- **WHEN** notifications cannot be started for a root, for example because the platform or mount does not support them or a watch limit is reached
- **THEN** status reports that live notifications are inactive for that root
- **AND** periodic reconciliation continues to converge the index for that root
- **AND** other roots are unaffected

#### Scenario: Notification queue overflow
- **WHEN** the operating system reports that change notifications for a root were dropped
- **THEN** the server schedules a full reconciliation of that root without waiting for the periodic interval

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

A successful MCP rename or move SHALL promptly update the affected in-memory index paths before reporting unqualified success. Older scan or notification observations SHALL NOT undo that update. Index failures after the filesystem changes SHALL explicitly report partial success and trigger recovery, without retrying or reversing the filesystem operation automatically.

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

### Requirement: Index status exposes completeness, freshness and live notification state

The server SHALL expose `get_media_index_status(root_id)` with the known record count, current activity, current-process verification state, whether live change notifications are active, last successful reconciliation time in this process, and explicit errors. Scanning, verified idle, degraded, and error states SHALL be distinguishable. Status SHALL NOT disclose configured absolute host paths.

#### Scenario: Scanning is not reported as complete
- **WHEN** a discovery pass is incomplete and no pass has succeeded for the root in this process
- **THEN** status identifies the current activity and currently known count
- **AND** reports the root as unverified with no last successful reconciliation time

#### Scenario: Successful pass followed by an error
- **WHEN** a root completed an earlier pass but its latest pass fails
- **THEN** status preserves the last successful reconciliation time
- **AND** reports degraded current verification and the latest failure using root identifiers and relative paths rather than absolute host paths

#### Scenario: Live notification state is visible
- **WHEN** a client requests status for a root
- **THEN** the response states whether live change notifications are currently active for that root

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

### Requirement: Index configuration compatibility

Existing configurations containing only `media_roots` and `catalog_root` SHALL remain valid. The optional `index` object SHALL accept only a positive finite `reconcile_interval_seconds`. Invalid index settings, including any other key in the `index` object, SHALL produce explicit configuration errors before background indexing starts.

#### Scenario: Existing configuration remains usable
- **WHEN** the server receives a valid existing two-key configuration
- **THEN** it uses the documented default reconciliation interval without requiring edits to that configuration

#### Scenario: Invalid index configuration
- **WHEN** the reconciliation interval is not a positive finite number
- **THEN** the server reports a configuration error before starting background indexing

#### Scenario: Unknown index setting
- **WHEN** the configuration's `index` object contains any key other than `reconcile_interval_seconds`, such as the former `database_path`
- **THEN** the server reports a configuration error before starting background indexing

### Requirement: Server-owned lifecycle and existing tool compatibility

Background indexing and change notifications SHALL run only while the MCP server is running, stop cooperatively on shutdown, and release their notification resources after the worker stops. Existing filesystem tools SHALL continue validating live paths, preserving confinement, metadata, checksum, JSON inventory, and no-overwrite behavior. Existing startup validation of unavailable media and catalog directories SHALL remain unchanged.

#### Scenario: Shutdown during discovery
- **WHEN** the MCP server shuts down during background discovery
- **THEN** it cancels further scheduled passes, stops discovery and change notifications cooperatively, and releases notification resources after worker termination
- **AND** it does not mark the interrupted pass as successfully complete

#### Scenario: Cached record does not authorize a filesystem operation
- **WHEN** a cached path has disappeared or become unsafe and a client invokes an existing filesystem tool
- **THEN** the tool validates the current filesystem and reports the same access failure it would report without the index

#### Scenario: Missing configured directory at startup
- **WHEN** a configured media or catalog directory is unavailable at startup
- **THEN** the server retains its existing fail-fast configuration behavior rather than serving the index in a new offline mode

### Requirement: Rename-candidate metadata reads stay outside indexing

Reading embedded date metadata of rename candidates, as defined by the media filename normalization capability, is the only permitted content read on indexed files. It SHALL happen only after indexing has observed those files, outside directory traversal and notification handling, and SHALL NOT delay either.

#### Scenario: Candidate metadata is read outside traversal
- **WHEN** the index holds rename candidates and their embedded date metadata is read
- **THEN** reading happens after those files were indexed, outside directory traversal and notification handling
- **AND** files that are not rename candidates are not opened

#### Scenario: Traversal is unaffected by metadata reading
- **WHEN** a discovery pass or notification handling runs while candidate metadata is being read
- **THEN** indexing activity itself still does not open files for content reads or checksum computation
