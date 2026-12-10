# media-file-index Specification

## Purpose

Maintain a persistent, automatically reconciled in-memory view of eligible files in the configured media root, making collection metadata and its freshness available to MCP clients and future file-oriented operations.

## Requirements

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

Reading embedded date metadata, as defined by the media filename normalization capability, is the only permitted content read on indexed files. It covers rename candidates after indexing has observed them, and the single source file of a `rename_media_file` call that needs its capture date. Both SHALL happen outside directory traversal, and traversal SHALL NOT wait for them. They MAY run while a pass is running, the first one included, and share the storage with it.

#### Scenario: Candidate metadata is read outside traversal
- **WHEN** the index holds rename candidates and their embedded date metadata is read
- **THEN** reading happens after those files were indexed, outside directory traversal
- **AND** files that are not rename candidates are not opened

#### Scenario: Rename reads one file on demand
- **WHEN** `rename_media_file` needs the capture date of its source and no current cached result exists
- **THEN** only that file's metadata is read, in the tool call, and indexing does not wait for it

#### Scenario: Traversal is unaffected by metadata reading
- **WHEN** a discovery or reconciliation pass runs while candidate metadata is being read
- **THEN** indexing activity itself still does not open files for content reads or checksum computation

#### Scenario: Stalled metadata read does not stop discovery
- **WHEN** a metadata read takes very long during the first full pass
- **THEN** the pass continues to index files and can end before the read does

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

### Requirement: Reconciliation interval runs after each full cycle

The periodic reconciliation interval SHALL be measured from the end of the previous full cycle, so a cycle that takes longer than the interval is not followed immediately by another. Prompt reconciliations requested outside the periodic schedule SHALL NOT wait for the interval.

#### Scenario: Long pass is followed by an idle interval
- **WHEN** a full reconciliation cycle takes longer than the configured reconciliation interval and succeeds
- **THEN** status reports the root as ready and verified for the configured interval before the next periodic cycle begins

#### Scenario: Prompt reconciliation is not delayed by the interval
- **WHEN** a prompt reconciliation of a root is requested, for example after an index failure following an MCP mutation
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

A light pass that cannot observe or list a directory SHALL report the failure in the root's `errors`, SHALL NOT remove records because of it, and SHALL NOT change the root's state. If the root is `ready`, the failure SHALL request a full pass without waiting for the full pass interval. A light-pass error SHALL remain until the next light pass or full pass ends without that failure.

#### Scenario: Directory cannot be checked
- **WHEN** a light pass of a `ready` root cannot read the modification time of a known directory or cannot list a changed one
- **THEN** status reports the failure in `errors` using the relative path
- **AND** no record is removed because of it
- **AND** a full pass starts without waiting for the full pass interval

#### Scenario: Failure while degraded
- **WHEN** a light pass of a `degraded` root cannot check a directory
- **THEN** the failure is reported in `errors` and the next full pass runs at its normal interval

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

### Requirement: Discovery visits folders in path order

A full pass SHALL visit the subfolders of each folder in ascending relative-path order, each with everything below it before the next, regardless of the order in which the filesystem lists them.

#### Scenario: Earlier folders are indexed first
- **WHEN** the first full pass is running over a library with the folders `2006/12`, `2007/01` and `2017/09`
- **THEN** the files in `2006/12` are indexed before those in `2007/01`, and those before the files in `2017/09`

#### Scenario: Filesystem lists folders in another order
- **WHEN** the filesystem lists `2017` before `2006`
- **THEN** the pass still visits `2006` first
