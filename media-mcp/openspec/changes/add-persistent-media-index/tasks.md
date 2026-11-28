# Tasks

## 1. Compatible configuration and dedicated state storage

- [x] 1.1 Extend typed configuration and shared loading in `media_server/config.py` with optional `index.database_path` and `index.reconcile_interval_seconds`, defaulting to a database beside the configuration under `.media-index/` and a 60-second inter-cycle delay; verify existing two-key configurations still load and focused configuration tests cover omitted settings, overrides, unknown keys, and invalid interval types/ranges.
- [x] 1.2 Validate the dedicated database location against media/catalog overlap, links/reparse points, and invalid existing destinations without creating media/catalog directories; verify temporary-directory tests reject unsafe locations and retain the existing missing-media/catalog startup failures.
- [x] 1.3 Document local writable state requirements, default location, explicit absolute override, and interval semantics in README, and ignore `.media-index/`; verify documentation matches configuration tests and generated state paths are ignored.

## 2. Durable records and complete in-memory loading

- [x] 2.1 Add focused index storage code with typed metadata, versioned SQLite schema, root bindings, content revisions, and transactional batches under a single connection owner; verify tests cover persistence reopen, rollback on failed writes, unsupported/corrupt storage errors, and no automatic reset.
- [x] 2.2 Enforce session-exclusive database ownership with a bounded lock timeout; verify a second connection/process cannot start against an owned database and can open it after the owner shuts down.
- [x] 2.3 Implement root-binding invalidation and batched keyset loading into full in-memory dictionaries with ordered relative-path keys and commit-before-publication updates; verify removed/rebound roots do not expose former records and all persisted records are available after loading without rescanning media.
- [x] 2.4 Add coherent in-memory status and page snapshots with revision tracking and explicit initial loading/unverified state; verify record counts and revisions correspond to the same published view, including transaction failures and partially loaded state.
- [x] 2.5 Document restart restoration, historical freshness timestamps, single-owner limitations, and persistence error recovery in README; verify examples align with storage behavior and do not suggest deleting corrupt state automatically.

## 3. Safe background discovery and periodic reconciliation

- [x] 3.1 Expose an iterative read-only indexing traversal in `media_server/filesystem.py`, sharing confinement, metadata, and marker eligibility helpers without changing existing inventory failure semantics; verify focused tests include extensionless/arbitrary-extension files, nested marker exclusions, ancestor eligibility, and zero content/checksum/JSON writes.
- [x] 3.2 Report unsafe links/reparse points, inaccessible directories, and disappearing files as explicit incomplete observations while continuing independent paths; verify simulated errors prevent complete-root coverage and existing inventory/link rejection tests still pass.
- [x] 3.3 Add a lifecycle-independent coordinator worker that loads persisted state, scans automatically, publishes bounded batches, and waits interruptibly between cycles; verify controlled tests demonstrate incremental discovery without tool calls and repeated cycles without relying on long sleeps.
- [x] 3.4 Implement pass generations, successful-root-only unseen-record pruning, degraded coverage/retries, and independent root failure handling; verify create/modify/delete, file/directory rename, move, marker addition/removal, and runtime root unavailability converge correctly without pruning records on incomplete passes.
- [x] 3.5 Document polling-based eventual consistency, progress/freshness states, conservative root-wide pruning, and the absence of native notification or identity guarantees; verify the documented outcomes match reconciliation tests.

## 4. Durable mutation coordination

- [x] 4.1 Add prioritized, acknowledged rename/move index commands to the coordinator, updating source/destination eligibility and persistence before acknowledgment; verify successful commands survive reopening the database and handle moves into and out of excluded subtrees.
- [x] 4.2 Protect acknowledged mutations from older loading/scan upserts and pruning using pass epochs and source/destination invalidations, and service commands between bounded batches; verify deterministic barrier-based tests interleave rename/move with persisted loading, stale source observations, and destination pruning without resurrecting old paths.
- [x] 4.3 Surface explicit partial-success errors when filesystem mutation succeeds but indexing fails, mark failed/degraded state, and schedule recovery without repeating or reversing the filesystem operation; verify injected metadata/commit failures retain the actual filesystem outcome, publish no false successful index update, and reconcile after recovery.
- [x] 4.4 Document mutation durability, partial-success errors, and why callers must not blindly retry the filesystem operation; verify the described failure message and recovery behavior match focused mutation tests.

## 5. MCP lifecycle and additive tools

- [x] 5.1 Integrate coordinator startup/shutdown with the FastMCP lifespan while preserving existing configuration validation in `main`; verify lifespan tests start discovery automatically, stop during loading/scanning/waiting, close the worker-owned connection, reject pending work on shutdown, and do not mark cancelled passes complete.
- [x] 5.2 Add asynchronous rename/move MCP wrappers that offload blocking filesystem execution and index acknowledgment through `asyncio.to_thread`, keeping the existing wire-level arguments and successful path results; verify tool tests show status requests remain responsive while a mutation acknowledgment is paused and existing confinement/no-overwrite behavior is preserved.
- [x] 5.3 Register `get_media_index_status(root_id)` and `list_indexed_media_files(root_id, offset=0, limit=100)` with bounded limits, coherent revisions, deterministic ordering, and root-relative diagnostics; verify exact tool registration, recursive pages, empty out-of-range pages, invalid inputs, stale/degraded/error responses, and no filesystem/database reads in index query handling.
- [x] 5.4 Document both new MCP tool contracts, loading/scanning/ready/degraded/error states, restart verification, pagination revision changes, and unchanged existing tool behavior; verify examples match the tool tests and stdout remains reserved for MCP traffic.

## 6. End-to-end integration validation

- [x] 6.1 Add and run a temporary-root lifespan/stdio integration test that pauses initial discovery, requests status successfully, completes discovery, shuts down, changes files while stopped, and restarts to observe restored unverified data followed by reconciliation; verify background responsiveness, durable recovery, and worker cleanup in the same scenario without accessing configured production media.
- [x] 6.2 Run the focused configuration/filesystem/index/server tests together, then the existing repository suite and type checker with `uv run pytest` and `uv run mypy media_server`; verify all checks pass, no new runtime dependency is required, and only directly affected files changed.
