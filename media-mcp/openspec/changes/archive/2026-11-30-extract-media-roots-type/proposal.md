# Proposal

## Why

The configured media roots are passed around as a plain `dict[str, Path]`, and the rules about them are split across `config.py` (shape checks), `MediaFileService` (resolving and validating each root) and `validate_index_location` (iterating raw paths). `MediaFileService` therefore mixes owning the root set with performing file operations. Extracting a dedicated type gives the root set a single owner and a clear place for future root rules, without adding any rules now.

## What Changes

- Introduce a `MediaRoots` type that owns the configured root identifiers and paths: parsing the raw configuration value, listing identifiers, resolving and validating a root, and exposing validated bindings for the index.
- `parse_media_configuration` delegates `media_roots` parsing to `MediaRoots`; `MediaConfiguration.media_roots` becomes a `MediaRoots`.
- `MediaFileService` receives a `MediaRoots` instead of a dict and keeps only file operations and the catalog-vs-roots separation check.
- `validate_index_location` reads root paths through `MediaRoots`.
- No behaviour change: same validation, same error messages, same MCP tool results. No new rules (for example, no root-vs-root overlap check).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None. This is a pure internal refactor; the change sets `skip_specs: true`.

## Impact

- Code: new `media_server/media_roots.py`; `media_server/config.py`, `media_server/filesystem.py`.
- Internal API: `MediaFileService.__init__` signature and `MediaConfiguration.media_roots` type change. Callers inside the repo (`config.py`, tests in `tests/test_filesystem.py`, `tests/test_server.py`, `tests/test_index_coordinator.py`, `tests/test_config.py`) are updated.
- Unaffected: MCP tool names, arguments and results; `config.json` format; index database schema.
