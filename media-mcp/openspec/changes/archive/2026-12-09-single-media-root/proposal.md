# Proposal

## Why

The server was built to serve several media roots, each addressed by an identifier, but it is only ever deployed with one library. Every tool takes a `root_id` the client must first discover, and every internal component (configuration, filesystem service, index knowledge, reconciler scheduling, rename candidates) keeps per-root maps and loops that add code, tests and failure modes without any use. Serving exactly one media root makes the tools simpler to call and the implementation smaller.

## What Changes

- **BREAKING** Configuration: `media_roots` (an object of identifier → path) is replaced by `media_root`, a single absolute path string. A configuration that still has `media_roots` is rejected at startup with an error that names the replacement.
- **BREAKING** MCP tools: `root_id` is removed from `get_file_info`, `compute_checksum`, `create_inventory`, `rename_media_file`, `move_media_file`, `get_media_index_status`, `get_media_stats` and `get_rename_candidates`; they all act on the configured root.
- **BREAKING** The `list_configured_roots` tool is removed.
- **BREAKING** Responses no longer carry a root identifier: the `root_id` field is removed from index status, statistics, rename candidates and every error diagnostic (diagnostics keep `relative_path`, `code` and `message`).
- **BREAKING** `create_inventory` writes records directly under `catalog_root` instead of under `catalog_root/<root_id>/`. Existing records must be moved up one level once (documented in the README); otherwise they are not seen as existing and are created again.
- The "unknown root" error cases disappear, since no tool accepts a root identifier.
- Internally, per-root maps and loops are removed: `Libraries`, `MediaFileService`, `KnowledgeBase`, `MediaIndexReconciler` scheduling, `CaptureDateReader` cache keys and `CandidateWorker` results each handle the one root.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-file-index`: configuration names one `media_root`; indexing, reconciliation, failure isolation, status, statistics and diagnostics refer to the single root and no longer to root identifiers or other roots; the tools no longer take or report a root identifier.
- `media-filename-normalization`: `get_rename_candidates` takes no argument, reports no root identifier and has no unknown-root error.

## Impact

- Code: `media_server/config.py`, `libraries.py`, `filesystem.py`, `server.py`, `media_index.py` (diagnostic type), `media_index_reconciler.py`, `rename_candidates.py`, `knowledge/` (`base.py`, `root.py`).
- Tests: every test that builds a `Libraries` mapping, passes a `root_id` or asserts `root_id` fields, plus the multi-root reconciler tests, which are removed.
- Tooling and docs: `.claude/skills/verify/drive.py` (multi-root sandbox and configuration error cases), `README.md`, and the local `media_server/config.json`, which becomes `"media_root": "/mnt/media/source/Rodzinne"`.
- Clients: MCP clients and prompts that pass `root_id` or call `list_configured_roots` must be updated. The deployed catalog at `/mnt/media/catalog/rodzinne/` must be moved to `/mnt/media/catalog/` before `create_inventory` is next used.
- Ordering: the in-flight change `refresh-candidates-during-computation` also modifies the "Rename candidate tool" requirement; this change's delta is written on top of that version, so that change must be archived first.
