# Spec Delta

## ADDED Requirements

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

### Requirement: Path-based metadata held only in memory

The index SHALL identify records by configured root identifier and relative path, and store filename, size in bytes, and UTC modification time. Every indexed record SHALL be held only in server memory and SHALL NOT be written to persistent storage. Automatic indexing SHALL neither read file contents nor calculate checksums.

#### Scenario: Metadata is indexed without reading content
- **WHEN** background discovery or a change notification encounters an eligible regular file
- **THEN** its relative path, filename, byte size, and UTC modification time are indexed
- **AND** the indexing activity does not open the file for content reads or checksum computation

#### Scenario: Index state is not persisted
- **WHEN** the server indexes files and later stops
- **THEN** it has created no index database or other persistent index state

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

## MODIFIED Requirements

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

## REMOVED Requirements

### Requirement: Durable restart recovery and root association
**Reason**: Index metadata is no longer persisted. Each process rebuilds the index from the live filesystem, so neither restored unverified records nor records bound to a former root directory can exist.
**Migration**: None required by clients. After a restart, use `get_media_index_status` to wait until `verified` is true before treating a listing as complete. Operators can delete an old `.media-index/` directory or the `media_project-media-index` Docker volume; the server ignores them.

### Requirement: Compatible configuration and persistence failures
**Reason**: Persistent storage, its configurable location and its failure modes no longer exist. They are replaced by "Index configuration compatibility".
**Migration**: Remove `index.database_path` from configuration files. Keep `index.reconcile_interval_seconds` if it is used.

### Requirement: Path-based metadata and full in-memory representation
**Reason**: Its scenario about loading persisted state no longer applies. Replaced by "Path-based metadata held only in memory", which keeps the same metadata and no-content-read guarantees.
**Migration**: None for clients; record fields are unchanged.

### Requirement: Index status exposes completeness and freshness
**Reason**: The `loading` activity and persistence failure states no longer exist. Replaced by "Index status exposes completeness, freshness and live notification state", which adds the live notification flag.
**Migration**: Clients must not expect `state: "loading"`. They can read the new notification-state field of the status response.
