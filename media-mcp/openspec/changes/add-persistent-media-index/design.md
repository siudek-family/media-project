# Design

## Context

See `proposal.md` for motivation and `specs/media-file-index/spec.md` for the behavior contract. `MediaFileService` currently operates directly on storage; `_walk_files` recursively applies inventory exclusions but aborts on unsafe entries. `create_inventory` writes independent JSON records and computes checksums. Neither is an appropriate background index implementation.

`server.main` loads configuration synchronously and calls `FastMCP.run()`. The installed MCP 1.x API supports a lifespan callback, providing a natural owner for background startup and shutdown. Configuration currently accepts exactly `media_roots` and `catalog_root`, and tests require startup failure when either configured directory is missing. Those existing startup checks remain intact.

The confirmed index scope is persistent path-based metadata with a full in-memory representation, no stable identity across renames, and the existing inventory exclusions. Media storage type is unknown; no local/network assumptions can support notification-only monitoring.

## Goals / Non-Goals

**Goals:**
- Isolate filesystem traversal and database work from the MCP event loop and index queries.
- Use one publication path for durable records and coherent in-memory updates.
- Preserve live filesystem validation and distinguish stale, partial, and failed observations.
- Bound database batches and tool responses without limiting the final in-memory collection.

**Non-Goals:**
- An independent daemon that continues after the MCP process exits.
- Sharing one database between concurrently running server instances.
- Making SQLite or an entire recursive traversal an atomic snapshot of a changing filesystem.
- Changing JSON inventory semantics, introducing native notification dependencies, or deducing identity from checksums, inode numbers, size, or timestamps.

## Decisions

### 1. Server-owned background coordinator and single database owner

Use the FastMCP lifespan to start a non-daemon worker owned by an index coordinator and stop it in `finally`. Keep media/catalog validation before `mcp.run()` as today. The worker opens SQLite, loads records in batches, reconciles roots, drains mutation commands, and waits interruptibly between cycles. The event loop does not perform blocking traversal or database work.

The worker alone uses its SQLite connection. A short-lived lock protects in-memory publication and page/status snapshots. Do not hold this lock during filesystem traversal, SQL transactions, worker joins, or filesystem tool execution. Index tools read memory only. The worker checks stop requests and mutation commands between bounded batches, including during persisted loading. Use asynchronous MCP rename/move wrappers and `asyncio.to_thread` for the blocking filesystem operation and acknowledgment wait: the installed SDK invokes synchronous tool functions directly, so a synchronous wait would block its event loop. Keep `MediaFileService` synchronous and preserve the wire-level tool signatures and return values.

A lifespan-owned worker is simpler than a separate daemon or multiple writers and prevents work from outliving the server. Asynchronous scheduling alone would not make blocking directory enumeration non-blocking.

### 2. Separate SQLite state with compatible optional configuration

Extend the configuration with an optional `index` object:

| Setting | Proposed default | Validation |
|---|---|---|
| `database_path` | `<configuration-directory>/.media-index/index.sqlite3` | Absolute when explicitly supplied; reject overlap with media roots or catalog, links/reparse points, and a non-regular existing database |
| `reconcile_interval_seconds` | `60` | Positive finite number, excluding booleans |

The defaults are planning choices, not previously confirmed user preferences. Resolving the default beside the configuration gives each installation a stable state location without changing existing configurations. Document that this directory must be on writable local storage; operators with configuration files on a share must provide a local override. Do not guess mount types or place the database inside the existing catalog. Create only the dedicated state directory as needed, without creating media or catalog directories.

Keep strict unknown-key rejection at both configuration levels. An absent `index` object or omitted optional settings uses defaults. Retain `load_media_service` as the filesystem-service entry point or extract a shared loader rather than duplicating configuration parsing. Add `.media-index/` to ignore rules during implementation.

Use standard-library SQLite, a versioned schema, transactions, and normal durable journaling rather than relaxed durability settings. Acquire and retain a session-exclusive database lock, with a bounded busy timeout, so a second server using the same database fails explicitly instead of maintaining a divergent memory copy. Validate ownership before serving restored rows. Do not silently reset corrupt or unsupported databases.

This avoids a new dependency and avoids altering existing JSON records. Per-file JSON is unsuitable for transactional reconciliation; a network database or shared multi-process cache would exceed the confirmed scope.

### 3. Root-bound records, revisions, and in-memory publication

Persist:
- A schema version.
- Root bindings: root identifier and normalized validated absolute directory, used internally only.
- File records keyed by `(root_id, relative_path)`, with filename, size, UTC modification time, and scan-generation bookkeeping.
- Per-root content revision and last successful reconciliation timestamp.

Use typed records rather than extending untyped dictionaries throughout new coordination code. Public records retain the existing metadata field names and POSIX-form relative paths.

Before loading records, remove or invalidate bindings for removed roots and identifiers whose configured directory changed. Never publish the former binding's rows under a new root. Persisted timestamps are historical facts; current-process verification starts false regardless of what the previous process reported.

Load all applicable records in bounded batches into root-keyed memory dictionaries. Use keyset pagination over root/path keys rather than a long-lived SQLite cursor across mutation commits or offset pagination over changing rows. Mark loading complete only when the entire persisted set is loaded. Then begin initial discovery without waiting for a tool call. Apply incremental scan batches throughout discovery.

For each update, commit the database transaction before publishing its in-memory delta and revision under the lock. Failed transactions publish no success-shaped replacement. Each page copies records, count, revision, and status from one locked memory view. Maintain ordered relative-path keys when publishing batches so every page request does not sort the full collection. Revisions change when published records change; separate activity/status updates do not imply a frozen multi-request snapshot.

The full index remains in memory as requested. SQLite is durability, not an on-demand substitute for that representation.

### 4. Polling-based discovery with explicit observation outcomes

Schedule a scan cycle immediately after persisted loading, then wait the configured interval after each complete cycle before starting the next. Roots are processed independently with cooperative batch boundaries; failure in one does not abort later roots. The interval is a delay between cycles, not a maximum change-detection latency: enumeration time also contributes.

Expose a read-only traversal for indexing that reuses the service's confinement, link/reparse detection, metadata extraction, and marker eligibility checks. Share eligibility helpers where appropriate, but do not turn the existing inventory tool into a tolerant operation or make the background worker write JSON/checksums.

Use an iterative traversal rather than unbounded Python recursion. Check markers at every visited directory and ancestors when assessing mutation destinations. Enumerate without following links; report unsafe entries and expected filesystem failures as root-relative diagnostics, then continue with independent directories. A file disappearing between enumeration and metadata lookup marks the pass unstable rather than silently proving deletion.

Maintain a pass generation and mark successfully observed rows as seen in that generation. Add/update discovered rows incrementally. Prune unseen rows only after the entire root completes a successful, uncancelled, stable pass. On any inaccessible or rejected portion, retain unseen rows for that root, mark coverage degraded, and retry later. This conservative root-wide pruning policy is deliberately simpler than subtree coverage accounting.

A valid excluded subtree is intentional coverage, not an error: after a successful pass, formerly indexed files beneath a newly added marker are pruned. Removing a marker allows discovery on the next pass. Directory renames naturally produce new relative paths and pruning of old ones.

Native notifications could later request earlier reconciliation, but are not part of this change. Polling works without knowing storage type, at the cost of recurring metadata I/O.

### 5. Mutation commands prevent older scans from undoing tool changes

Existing rename/move tools continue to execute and validate through `MediaFileService`. After a filesystem operation succeeds, submit an index mutation command and await its durable acknowledgment before returning the existing successful path result. Do not hold an index lock while performing or waiting for the filesystem operation.

The worker prioritizes commands between bounded loading/scan batches. A command removes the old key and, after live metadata and exclusion validation, upserts the eligible destination. Moving into an excluded subtree removes only the old key; moving out creates the destination entry.

Assign each scan pass a starting mutation epoch. Retain source/destination path invalidations for commands acknowledged since that epoch until the overlapping pass ends. Discard scan upserts and pruning decisions for those paths when based on the older pass. Mark new destination rows as seen for the active generation. During persisted loading, prevent later loaded rows from overwriting acknowledged mutations using the same path invalidations. An observation published before a command is harmless because the command supersedes it; one arriving afterward is discarded.

Persisted-load bookkeeping need not survive restarts: the next process performs reconciliation. Scan epochs are not durable file identities or an operation history.

If the filesystem changes but metadata acquisition, command processing, or SQLite persistence fails, report an explicit partial-success tool error describing that the filesystem operation completed. Mark index verification degraded/error, record affected paths for recovery, and request reconciliation when persistence becomes usable. Do not rerun or reverse the filesystem operation. Failed filesystem operations submit no successful mutation.

This avoids locking the entire scan around tools, which would block mutations for large collections, and prevents naive scan replacement from resurrecting old paths.

### 6. Additive status and paginated listing

Add:
- `get_media_index_status(root_id)`.
- `list_indexed_media_files(root_id, offset=0, limit=100)`, with `1 <= limit <= 1000`.

Status includes `root_id`, `record_count`, `state` (`loading`, `scanning`, `ready`, `degraded`, or `error`), `verified`, `last_successful_reconciliation_at`, and structured errors. `verified` means complete persisted loading and a successful latest full observation in this process, not a real-time guarantee. Beginning a new pass reports `scanning`; the prior successful timestamp remains visible. A failed pass sets `verified` false. Persistence failures take precedence as `error`.

Listing returns `records`, `offset`, `limit`, `total_count`, `revision`, and the same status/freshness information. It is recursive across the selected root, unlike the unchanged single-directory `list_media_files`. Offset past the end returns an empty page; invalid numeric inputs and unknown roots fail explicitly. Separate requests can observe different revisions; clients needing a stable multi-page collection must detect a changed revision and restart pagination.

Initial loading can expose already published records with explicit partial status. A database-open failure is a lifespan startup error; a load failure after startup is an index error visible to tools. Persistence errors do not fabricate an empty complete collection. Existing filesystem tools can continue if the background index later fails.

Public diagnostics identify root and relative paths, not configured absolute directories or database filenames. Detailed operational errors go to stderr only; stdout remains exclusively MCP protocol traffic.

### 7. Cooperative shutdown, recovery, and validation

On shutdown, stop scheduling passes, signal the worker, complete or roll back the active bounded transaction, decline new mutation commands explicitly, and join the worker off the event loop. The worker closes SQLite in its own cleanup after it stops using the connection. Never mark a cancelled pass complete. Committed batches remain recoverable after crashes.

Recoverable background I/O and persistence failures are logged and surfaced; later cycles can retry with the same database without clearing it. Corruption or unsupported schema requires operator intervention, not automatic deletion. Unexpected programming failures are reported as failed worker state rather than caught as ordinary missing files.

Use temporary-directory tests, controllable scan steps, and synchronization barriers instead of long sleeps or production media access. Test actual restart recovery, in-memory pagination without filesystem reads, and interleaved mutation/scan outcomes. Add a lifespan/stdio smoke test demonstrating that status requests succeed while initial discovery is deliberately paused and that normal shutdown stops the worker.

## Risks / Trade-offs

- Full metadata index consumes memory proportional to collection size -> Store metadata only, batch loading/publication, and avoid retaining a second complete scan snapshot.
- Polling large or remote trees can be expensive -> Default to a 60-second inter-cycle delay, expose progress, and allow tuning; do not promise a 60-second freshness bound.
- One rejected or unreadable directory delays deletion pruning for its root -> Preserve data conservatively and expose degraded coverage; subtree-specific pruning is deferred.
- A blocked operating-system filesystem call cannot be forcibly cancelled safely -> Keep work off the event loop, use cooperative boundaries, and document that shutdown can wait for the call to return.
- Concurrent filesystem changes do not yield an atomic tree snapshot -> Guarantee convergence for stable changes, report observed instability, and protect acknowledged MCP mutations from older scan results.
- Default state beside configuration may be unwritable or on a share -> Fail explicitly and document the absolute local database override.
- Two server instances cannot share this index -> Enforce exclusive ownership and require separate databases for separate instances.
- Existing per-file JSON inventory becomes stale after renames just as it does today -> Keep its behavior unchanged; this index does not promise to synchronize those records.

## Migration Plan

1. Introduce optional index settings with the documented defaults; preserve existing media/catalog startup validation and unknown-key rejection.
2. On first startup, initialize a versioned database in the dedicated state location. On subsequent starts, load its committed records before initial reconciliation.
3. Add the two tools without changing existing signatures or successful return values. Update exact tool-registration tests and document eventual consistency and partial-success mutation errors.
4. Document writable local storage requirements, the polling interval semantics, exclusions, restart behavior, and status states.
5. Rollback consists of running the previous server version, which ignores the separate generated state directory. Configurations with an explicit `index` object must remove that optional object because the previous parser rejects unknown keys. Preserve the database for a later upgrade; no media files or JSON inventory records are migrated.
