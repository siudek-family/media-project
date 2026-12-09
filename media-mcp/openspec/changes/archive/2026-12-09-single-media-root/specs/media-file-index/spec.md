## ADDED Requirements

### Requirement: Single configured media root

The configuration SHALL name exactly one media root as `media_root`, an absolute directory path string. Every tool SHALL act on that root and SHALL NOT accept a root identifier. Responses and diagnostics SHALL NOT contain a root identifier. The server SHALL NOT offer `list_configured_roots`.

#### Scenario: Tools act on the configured root
- **WHEN** a client calls `get_file_info` with only a relative path
- **THEN** the path is resolved inside the configured media root

#### Scenario: Former multi-root configuration
- **WHEN** the configuration contains `media_roots` instead of `media_root`
- **THEN** the server reports a configuration error naming `media_root` before starting background indexing

#### Scenario: Media root is not a string
- **WHEN** `media_root` is an object, a list, a number or an empty string
- **THEN** the server reports a configuration error before starting background indexing

#### Scenario: Root listing tool is not offered
- **WHEN** a client lists the server's tools
- **THEN** `list_configured_roots` is not offered and no tool has a `root_id` parameter

### Requirement: Inventory records are written directly in the catalog

`create_inventory` SHALL write each per-file JSON record at the file's relative path below `catalog_root`, without a root-identifier directory, and SHALL keep its existing behavior of skipping records that already exist.

#### Scenario: Record path mirrors the media path
- **WHEN** `create_inventory` runs and the media root holds `2020/05/a.jpg`
- **THEN** its record is `2020/05/a.jpg.json` directly below `catalog_root`

## MODIFIED Requirements

### Requirement: Automatic background indexing

On every start the server SHALL automatically discover eligible files in the configured root recursively, building the index from an empty in-memory state without requiring a tool call. Filesystem traversal SHALL run outside MCP request handling, and tools SHALL remain available while indexing progresses.

#### Scenario: Initial discovery without a client request
- **WHEN** the server starts with valid configuration
- **THEN** background discovery of the configured root begins without a client invoking a scan
- **AND** eligible records become available incrementally until a successful pass covers the root

#### Scenario: Restart rebuilds the index
- **WHEN** the server restarts
- **THEN** no index records from the previous process are served
- **AND** status reports the root as scanning and unverified, with the records discovered so far, until its first successful pass in this process

#### Scenario: Tools remain available during discovery
- **WHEN** a client requests index status or an existing tool while discovery is in progress
- **THEN** the server handles the request without waiting for discovery of the whole collection
- **AND** index responses explicitly report that discovery is incomplete

### Requirement: Path-based metadata held only in memory

The index SHALL identify records by relative path within the configured root, and store filename, size in bytes, and UTC modification time. Every indexed record SHALL be held only in server memory and SHALL NOT be written to persistent storage. Automatic indexing SHALL neither read file contents nor calculate checksums.

#### Scenario: Metadata is indexed without reading content
- **WHEN** background discovery or reconciliation encounters an eligible regular file
- **THEN** its relative path, filename, byte size, and UTC modification time are indexed
- **AND** the indexing activity does not open the file for content reads or checksum computation

#### Scenario: Index state is not persisted
- **WHEN** the server indexes files and later stops
- **THEN** it has created no index database or other persistent index state

### Requirement: Inventory eligibility and filesystem confinement

Indexing SHALL include regular files without extension filtering and exclude directories containing a regular `no_media.json` marker and all their descendants. It SHALL stay within the configured root and never follow symbolic links or reparse points. Rejected paths SHALL be reported without preventing discovery of independent accessible paths.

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
- **AND** it does not claim complete successful coverage of the root

### Requirement: Ongoing reconciliation of external changes

The server SHALL periodically reconcile the root by full passes over the whole root and by light passes; only these bring changes made outside MCP into the index. A successful full pass SHALL reflect observable additions, deletions, metadata modifications, file and directory renames, and moves. The server SHALL NOT subscribe to filesystem change notifications. Stable file identity and operation history SHALL NOT be required; renames and moves SHALL be represented by current paths.

#### Scenario: External file changes converge
- **WHEN** a file is created, modified, deleted, renamed, or moved outside MCP and remains in that state through a successful full pass
- **THEN** the index reflects its current eligible path and metadata and no longer returns obsolete paths

#### Scenario: External directory rename
- **WHEN** an eligible directory is renamed outside MCP
- **THEN** the next successful full pass reflects the current paths of its eligible descendants
- **AND** the former descendant paths are removed

#### Scenario: Changes missed by notifications converge
- **WHEN** a change produces no notification, for example on a mount that does not deliver them
- **THEN** the next light pass or successful full pass that observes it reflects the change

#### Scenario: External changes wait for the next pass
- **WHEN** a file changes outside MCP between two passes
- **THEN** the index does not reflect the change before the next pass that observes it: a light pass for added, deleted, renamed or moved entries, a successful full pass for any change

#### Scenario: Changes while the server is stopped
- **WHEN** files change while the server is not running
- **THEN** the discovery pass after restart builds the index from the current filesystem, so those changes are reflected once it succeeds

### Requirement: Incomplete observations do not prove deletion

The server SHALL distinguish successful coverage from inaccessible, rejected, cancelled, or unstable observations. It SHALL retain previously indexed records whose absence has not been established by a successful full pass or by a complete listing of their parent directory in a light pass, report degraded coverage, and retry on later passes.

#### Scenario: Root becomes unavailable after startup
- **WHEN** the previously indexed root becomes unavailable during a background pass
- **THEN** its previous records are retained and marked as not currently verified
- **AND** status reports the failure and later passes retry

#### Scenario: Directory cannot be enumerated
- **WHEN** a background pass encounters a permission or I/O error for part of the root
- **THEN** previously indexed records are not removed merely because they were not observed
- **AND** successfully observed metadata can still be added or updated
- **AND** status does not report a complete successful pass

### Requirement: Index configuration compatibility

Configurations containing only `media_root` and `catalog_root` SHALL be valid. The optional `index` object SHALL accept only a positive finite `reconcile_interval_seconds`, the interval between full passes (default 600), and a positive finite `light_pass_interval_seconds`, the interval between light passes (default 30). Invalid index settings, including any other key in the `index` object, SHALL produce explicit configuration errors before background indexing starts.

#### Scenario: Existing configuration remains usable
- **WHEN** the server receives a valid configuration with only `media_root` and `catalog_root`
- **THEN** it uses the documented default intervals, 600 s between full passes and 30 s between light passes

#### Scenario: Invalid index configuration
- **WHEN** the full pass or light pass interval is not a positive finite number
- **THEN** the server reports a configuration error before starting background indexing

#### Scenario: Unknown index setting
- **WHEN** the configuration's `index` object contains any key other than `reconcile_interval_seconds` and `light_pass_interval_seconds`, such as the former `database_path`
- **THEN** the server reports a configuration error before starting background indexing

### Requirement: Media statistics tool

The server SHALL expose `get_media_stats()` returning, from the in-memory index only, total file count and bytes, media file count and bytes (all kinds except `other`), and file count and bytes per media kind, with every kind always present. The response SHALL include the root's index freshness fields (state with its state-specific fields, revision, errors) and SHALL NOT traverse the filesystem or disclose absolute host paths.

#### Scenario: Statistics of a verified root
- **WHEN** the verified root contains two `.jpg` files of 10 and 20 bytes, one `.mp4` file of 100 bytes and one `.json` file of 5 bytes
- **THEN** the totals are 4 files and 135 bytes
- **AND** media files are 3 files and 130 bytes
- **AND** per kind, `image` is 2 files and 30 bytes, `video` is 1 file and 100 bytes, `audio` is 0 files and 0 bytes, and `other` is 1 file and 5 bytes

#### Scenario: Statistics while scanning
- **WHEN** a client requests statistics before the first full pass of the root has succeeded in this process
- **THEN** the response contains statistics for the records known so far
- **AND** reports the state `scanning`

#### Scenario: Statistics follow index changes
- **WHEN** an indexed file is deleted, resized or renamed to a different extension and the index has applied the change
- **THEN** the next statistics response reflects the change and reports a higher revision

#### Scenario: Unknown root
- **WHEN** a client still passes a `root_id` argument, as clients written for several roots did
- **THEN** the argument has no effect and the response describes the configured root

### Requirement: Index status exposes completeness and freshness

The server SHALL expose `get_media_index_status()` with the known record count, the revision, the state and explicit errors. The state SHALL be an object whose `name` is `scanning`, `reconciling`, `ready`, `degraded` or `error` and which carries only the fields valid in that state: `verified_at` in `reconciling` and `ready`, and `lists_checked_at` in `reconciling`, `ready` and `degraded`. No status field SHALL be `null`. Status SHALL NOT disclose configured absolute host paths.

#### Scenario: Scanning is not reported as complete
- **WHEN** a discovery pass is incomplete and no full pass has succeeded since the root's last unverified state
- **THEN** status reports the state `scanning` with the currently known count and no `verified_at`

#### Scenario: Successful pass followed by an error
- **WHEN** the root completed an earlier full pass but its latest full pass fails
- **THEN** status reports the state `degraded` or `error` without `verified_at`
- **AND** reports the latest failure using relative paths rather than absolute host paths

#### Scenario: No live notification state
- **WHEN** a client requests status
- **THEN** the response contains no live notification field

#### Scenario: Verified state carries its times
- **WHEN** the root's latest full pass succeeded
- **THEN** status reports the state `ready` with `verified_at`, the UTC time that pass ended, and `lists_checked_at`, the UTC time of the latest full or light pass that ended

#### Scenario: Light pass moves only the listing time
- **WHEN** a light pass of a `ready` root ends
- **THEN** `lists_checked_at` advances to the time it ended and `verified_at` is unchanged

#### Scenario: No null fields
- **WHEN** a client requests status in any state
- **THEN** every field present has a non-null value and fields not valid in that state are absent

### Requirement: Light pass failures

A light pass that cannot observe or list a directory SHALL report the failure in the root's `errors`, SHALL NOT remove records because of it, and SHALL NOT change the root's state. If the root is `ready`, the failure SHALL request a full pass without waiting for the full pass interval. A light-pass error SHALL remain until the next light pass or full pass ends without that failure.

#### Scenario: Directory cannot be checked
- **WHEN** a light pass of a `ready` root cannot read the modification time of a known directory or cannot list a changed one
- **THEN** status reports the failure in `errors` using the relative path
- **AND** no record is removed because of it
- **AND** a full pass starts without waiting for the full pass interval

#### Scenario: Failure while degraded
- **WHEN** a light pass of a `degraded` root cannot check a directory
- **THEN** the failure is reported in `errors` and the next full pass runs at its normal interval
