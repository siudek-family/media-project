# Proposal

## Why

The media MCP server currently discovers files only when a tool reads a directory or generates a JSON inventory. A persistent, automatically maintained index will provide a complete in-memory view of the collection for future file-oriented operations without repeatedly traversing storage on demand.

## What Changes

- Start recursive discovery and ongoing reconciliation as background activities owned by the MCP server lifecycle.
- Persist path-based metadata across restarts and load the entire index into memory, explicitly reporting loading, scanning, freshness, and failures.
- Include all regular files regardless of extension, excluding directories marked with `no_media.json` and their descendants; never follow links or reparse points.
- Detect external additions, deletions, metadata changes, moves, renames, and directory changes through periodic reconciliation. Treat renames and moves as old-path removal and new-path addition, without durable file identity.
- Apply successful MCP rename/move changes promptly to the index, without allowing older scan results to undo them.
- Add bounded, paginated index listing and index-status MCP tools while preserving the behavior of existing filesystem tools.
- Add backward-compatible index configuration, with a local SQLite database separate from media files and existing JSON inventory records.
- Keep automatic checksum computation, content reads, annotations, operation history, native notification integrations, and stable identity tracking out of scope.

## Capabilities

### New Capabilities

- `media-file-index`: Persistent and in-memory file metadata, background discovery and reconciliation, safe handling of incomplete observations, and MCP visibility into index contents and freshness.

### Modified Capabilities

None. The project currently has no durable OpenSpec capability specifications.

## Impact

- `media_server/server.py`: lifecycle management, additive index tools, and coordination with existing mutation tools.
- `media_server/filesystem.py`: reuse confinement and inventory eligibility rules through a read-only indexing traversal that reports incomplete observations.
- `media_server/config.py`: optional validated index settings without invalidating existing two-key configurations.
- New focused index persistence and background coordination modules using Python's standard-library SQLite and concurrency facilities; no new runtime dependency is planned.
- Existing tests plus focused index, lifecycle, configuration, and concurrency tests; README setup/status documentation and generated-database ignore rules.
- Persistence adds a writable local state location. Background scans introduce recurring metadata I/O, and restored data remains potentially stale until verified.
