# Proposal

## Why

Media libraries hold hundreds of thousands of files, so exposing them as lists is not useful to MCP clients: `list_media_files` returns an unbounded single-directory dump, and paging through `list_indexed_media_files` would take hundreds of calls that no client benefits from. End users already browse the media files directly, so the server's role is to give an overview of the collection, and later to report files that need attention (wrong naming, missing transcription), not to act as a file browser.

## What Changes

- Add a `get_media_stats(root_id)` MCP tool that summarizes one root from the in-memory index: total files and bytes, media files and bytes, counts and bytes per media kind (image, video, audio, other), and a bounded per-extension breakdown, together with the index freshness fields so clients can tell partial numbers from verified ones.
- Classify files into media kinds by a fixed, case-insensitive extension table. Classification affects only statistics; index eligibility stays extension-agnostic. The same classification is intended to be reused by later "find files needing attention" tools.
- **BREAKING** Remove the `list_indexed_media_files` tool and its pagination contract.
- **BREAKING** Remove the `list_media_files` tool (single-directory live listing).
- Per-file tools that take a known path (`get_file_info`, `compute_checksum`, `rename_media_file`, `move_media_file`) and `create_inventory`, `list_configured_roots` and `get_media_index_status` are unchanged.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-file-index`: remove the "Bounded index listing" requirement; add requirements for media-kind classification, the media statistics tool, and the absence of file-enumeration tools.

## Impact

- Code: `media_server/server.py` (tool registration), `media_server/index.py` (statistics view, aggregate maintenance, removal of page listing), `media_server/filesystem.py` (removal of `list_media_files`).
- Tests: `tests/test_index.py`, `tests/test_index_coordinator.py`, `tests/test_index_integration.py`, `tests/test_server.py` and `tests/test_filesystem.py` rely on listing tools or `IndexView.page` and need to move to the statistics tool or internal accessors.
- Docs: `README.md` tool list and "Index MCP tools" section.
- MCP clients that call either listing tool will get an unknown-tool error and must switch to `get_media_stats` or the per-file tools.
- No configuration, dependency or persistence changes.
