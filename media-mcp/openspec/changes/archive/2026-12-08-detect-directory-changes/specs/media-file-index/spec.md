# Spec Delta

## ADDED Requirements

### Requirement: Light pass detects directory listing changes

Between full passes the server SHALL run light passes of each root: it checks the modification time of every directory it knows in that root and re-lists only directories whose time differs from the recorded one, walking newly found subdirectories in full. A light pass SHALL apply the same eligibility, confinement and link rules as a full pass and SHALL NOT read file contents.

#### Scenario: File added outside MCP
- **WHEN** a file is added to a known directory outside MCP
- **THEN** the index includes it after the next light pass, without waiting for a full pass

#### Scenario: File deleted, renamed or moved outside MCP
- **WHEN** a file is deleted, renamed or moved between known directories outside MCP
- **THEN** after the next light pass the index no longer returns the former path and includes the current eligible path

#### Scenario: New directory
- **WHEN** a directory with eligible files is created or moved into a known directory outside MCP
- **THEN** after the next light pass the index includes the eligible files of its whole subtree

#### Scenario: Directory removed, renamed or moved away
- **WHEN** a known directory is deleted, renamed or moved outside MCP
- **THEN** after the next light pass the records of its former subtree are removed and any eligible files at its new location inside the root are indexed

#### Scenario: Marker added or removed
- **WHEN** a `no_media.json` marker is added to or removed from a known directory
- **THEN** after the next light pass the records of that directory's subtree are removed or discovered respectively

#### Scenario: Unchanged directories are not listed
- **WHEN** a light pass finds a directory's modification time equal to the recorded one
- **THEN** it neither lists that directory nor reads metadata of its files

#### Scenario: File modified in place
- **WHEN** a file's content or size changes without any entry being added, removed or renamed in its directory
- **THEN** a light pass need not reflect the change and the next successful full pass reflects it

### Requirement: Light pass scheduling

A root's light passes SHALL start only after its first full pass in this process has ended, SHALL run only while the root is `ready` or `degraded`, and SHALL never overlap a full pass. The interval between light passes of a root SHALL be measured from the end of the previous light pass of that root.

#### Scenario: No light pass before the first full pass
- **WHEN** a root's first full pass in this process has not ended
- **THEN** no light pass of that root runs

#### Scenario: Light passes continue while degraded
- **WHEN** a root's latest full pass ended with degraded coverage
- **THEN** light passes of that root keep running at their interval over the directories the server knows

#### Scenario: No light pass during a full pass or in error
- **WHEN** a root is `scanning`, `reconciling` or `error`
- **THEN** no light pass of that root runs

### Requirement: Light pass failures

A light pass that cannot observe or list a directory SHALL report the failure in the root's `errors`, SHALL NOT remove records because of it, and SHALL NOT change the root's state. If the root is `ready`, the failure SHALL request a full pass without waiting for the full pass interval. A light-pass error SHALL remain until the next light pass or full pass of that root ends without that failure.

#### Scenario: Directory cannot be checked
- **WHEN** a light pass of a `ready` root cannot read the modification time of a known directory or cannot list a changed one
- **THEN** status reports the failure in `errors` using the root identifier and relative path
- **AND** no record is removed because of it
- **AND** a full pass of that root starts without waiting for the full pass interval

#### Scenario: Failure while degraded
- **WHEN** a light pass of a `degraded` root cannot check a directory
- **THEN** the failure is reported in `errors` and the next full pass runs at its normal interval

## MODIFIED Requirements

### Requirement: Ongoing reconciliation of external changes

The server SHALL periodically reconcile every root by full passes over the whole root and by light passes; only these bring changes made outside MCP into the index. A successful full pass SHALL reflect observable additions, deletions, metadata modifications, file and directory renames, and moves. The server SHALL NOT subscribe to filesystem change notifications. Stable file identity and operation history SHALL NOT be required; renames and moves SHALL be represented by current paths.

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

The server SHALL distinguish successful coverage from inaccessible, rejected, cancelled, or unstable observations. It SHALL retain previously indexed records whose absence has not been established by a successful full pass or by a complete listing of their parent directory in a light pass, report degraded coverage, and retry on later passes. Failure in one root SHALL NOT prevent reconciliation of other roots.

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

### Requirement: Index status exposes completeness and freshness

The server SHALL expose `get_media_index_status(root_id)` with the known record count, the revision, the state and explicit errors. The state SHALL be an object whose `name` is `scanning`, `reconciling`, `ready`, `degraded` or `error` and which carries only the fields valid in that state: `verified_at` in `reconciling` and `ready`, and `lists_checked_at` in `reconciling`, `ready` and `degraded`. No status field SHALL be `null`. Status SHALL NOT disclose configured absolute host paths.

#### Scenario: Scanning is not reported as complete
- **WHEN** a discovery pass is incomplete and no full pass has succeeded for the root since its last unverified state
- **THEN** status reports the state `scanning` with the currently known count and no `verified_at`

#### Scenario: Successful pass followed by an error
- **WHEN** a root completed an earlier full pass but its latest full pass fails
- **THEN** status reports the state `degraded` or `error` without `verified_at`
- **AND** reports the latest failure using root identifiers and relative paths rather than absolute host paths

#### Scenario: No live notification state
- **WHEN** a client requests status for a root
- **THEN** the response contains no live notification field

#### Scenario: Verified state carries its times
- **WHEN** a root's latest full pass succeeded
- **THEN** status reports the state `ready` with `verified_at`, the UTC time that pass ended, and `lists_checked_at`, the UTC time of the latest full or light pass that ended

#### Scenario: Light pass moves only the listing time
- **WHEN** a light pass of a `ready` root ends
- **THEN** `lists_checked_at` advances to the time it ended and `verified_at` is unchanged

#### Scenario: No null fields
- **WHEN** a client requests status in any state
- **THEN** every field present has a non-null value and fields not valid in that state are absent

### Requirement: Reconciliation keeps a verified root verified

A full pass of a root whose previous full pass succeeded SHALL be reported as `reconciling` rather than `scanning`. While reconciling, the state SHALL keep the `verified_at` and `lists_checked_at` it had in `ready`; they SHALL change only when the pass ends.

#### Scenario: Reconciliation after a successful pass stays verified
- **WHEN** a full pass of a root starts while the root is `ready`
- **THEN** status reports the state `reconciling` with the same `verified_at` and `lists_checked_at` until the pass ends

#### Scenario: Pass after incomplete coverage is reported as scanning
- **WHEN** a full pass of a root starts while the root's latest full pass ended with degraded coverage
- **THEN** status reports the state `scanning` until a full pass succeeds

#### Scenario: Reconciling pass succeeds
- **WHEN** a reconciling full pass completes successfully
- **THEN** status reports the state `ready` with `verified_at` and `lists_checked_at` set to the time it ended

#### Scenario: Reconciling pass does not succeed
- **WHEN** a reconciling full pass encounters incomplete coverage or fails
- **THEN** status reports the state `degraded` or `error` respectively, without `verified_at`

### Requirement: Index configuration compatibility

Existing configurations containing only `media_roots` and `catalog_root` SHALL remain valid. The optional `index` object SHALL accept only a positive finite `reconcile_interval_seconds`, the interval between full passes (default 600), and a positive finite `light_pass_interval_seconds`, the interval between light passes (default 30). Invalid index settings, including any other key in the `index` object, SHALL produce explicit configuration errors before background indexing starts.

#### Scenario: Existing configuration remains usable
- **WHEN** the server receives a valid existing two-key configuration
- **THEN** it uses the documented default intervals, 600 s between full passes and 30 s between light passes, without requiring edits to that configuration

#### Scenario: Invalid index configuration
- **WHEN** the full pass or light pass interval is not a positive finite number
- **THEN** the server reports a configuration error before starting background indexing

#### Scenario: Unknown index setting
- **WHEN** the configuration's `index` object contains any key other than `reconcile_interval_seconds` and `light_pass_interval_seconds`, such as the former `database_path`
- **THEN** the server reports a configuration error before starting background indexing

### Requirement: Media statistics tool

The server SHALL expose `get_media_stats(root_id)` returning, from the in-memory index only, total file count and bytes, media file count and bytes (all kinds except `other`), and file count and bytes per media kind, with every kind always present. The response SHALL include the root's index freshness fields (state with its state-specific fields, revision, errors) and SHALL NOT traverse the filesystem or disclose absolute host paths.

#### Scenario: Statistics of a verified root
- **WHEN** a verified root contains two `.jpg` files of 10 and 20 bytes, one `.mp4` file of 100 bytes and one `.json` file of 5 bytes
- **THEN** the totals are 4 files and 135 bytes
- **AND** media files are 3 files and 130 bytes
- **AND** per kind, `image` is 2 files and 30 bytes, `video` is 1 file and 100 bytes, `audio` is 0 files and 0 bytes, and `other` is 1 file and 5 bytes

#### Scenario: Statistics while scanning
- **WHEN** a client requests statistics before the first full pass of a root has succeeded in this process
- **THEN** the response contains statistics for the records known so far
- **AND** reports the state `scanning`

#### Scenario: Statistics follow index changes
- **WHEN** an indexed file is deleted, resized or renamed to a different extension and the index has applied the change
- **THEN** the next statistics response reflects the change and reports a higher revision

#### Scenario: Unknown root
- **WHEN** a client requests statistics for a root identifier that is not configured
- **THEN** the tool reports an explicit error
