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

The server SHALL expose `get_media_index_status(root_id)` with the known record count, current activity, current-process verification state, whether live change notifications are active, last successful reconciliation time in this process, and explicit errors. Scanning, reconciling, verified idle, degraded, and error states SHALL be distinguishable. Status SHALL NOT disclose configured absolute host paths.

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

### Requirement: Reconciliation keeps a verified root verified

A full pass of a root whose previous pass succeeded SHALL be reported as reconciling rather than scanning. While reconciling, the root SHALL remain verified and keep its last successful reconciliation time; verification SHALL change only when the pass ends.

#### Scenario: Reconciliation after a successful pass stays verified
- **WHEN** a full pass of a root starts while the root is ready after a successful pass
- **THEN** status reports the state as reconciling
- **AND** reports the root as verified and preserves the last successful reconciliation time until the pass ends

#### Scenario: Pass after incomplete coverage is reported as scanning
- **WHEN** a full pass of a root starts while the root's latest pass ended with degraded coverage
- **THEN** status reports the state as scanning and the root as unverified until a pass succeeds

#### Scenario: Reconciling pass succeeds
- **WHEN** a reconciling pass completes successfully
- **THEN** status reports the root as ready and verified with an updated last successful reconciliation time

#### Scenario: Reconciling pass does not succeed
- **WHEN** a reconciling pass encounters incomplete coverage or fails
- **THEN** status reports the root as degraded or error respectively and as unverified
- **AND** preserves the last successful reconciliation time

### Requirement: Reconciliation interval runs after each full cycle

The periodic reconciliation interval SHALL be measured from the end of the previous full cycle, so a cycle that takes longer than the interval is not followed immediately by another. Prompt reconciliations requested outside the periodic schedule SHALL NOT wait for the interval.

#### Scenario: Long pass is followed by an idle interval
- **WHEN** a full reconciliation cycle takes longer than the configured reconciliation interval and succeeds
- **THEN** status reports the root as ready and verified for the configured interval before the next periodic cycle begins

#### Scenario: Prompt reconciliation is not delayed by the interval
- **WHEN** a prompt reconciliation of a root is requested, for example after a notification overflow or an index failure following an MCP mutation
- **THEN** the root is reconciled without waiting for the periodic interval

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
