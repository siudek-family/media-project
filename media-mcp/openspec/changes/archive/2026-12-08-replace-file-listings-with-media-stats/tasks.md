# Tasks

## 1. Media kind classification

- [x] 1.1 Add `media_server/media_kinds.py` with the fixed extension-to-kind table from design.md, an `extension_of(filename)` helper (`PurePosixPath(...).suffix.lower()`) and a `kind_of(extension)` function; verify with new tests in `tests/test_media_kinds.py` covering case-insensitivity, `README`, `.DS_Store`, `archive.tar.gz` and an unknown extension (`uv run pytest tests/test_media_kinds.py`)

## 2. Statistics in the index view

- [x] 2.1 Add per-extension totals to `RootView` and maintain them in `IndexView.publish` for added, updated and removed records (deleting zero-count entries); verify with `tests/test_index.py` cases for add, resize, extension-changing rename and removal
- [x] 2.2 Add `IndexView.stats(root_id)` returning status fields plus `total`, `media`, `by_kind` (all four kinds always present), `by_extension` (descending files, then extension, capped at 50) and `other_extensions`; verify with `tests/test_index.py` cases matching the spec scenarios (verified root, scanning root, unknown root, 3 extensions, 60 extensions)
- [x] 2.3 Add a randomized test that applies a sequence of publishes and removals and checks that `stats` equals a from-scratch recomputation over the records; verify it passes with `uv run pytest tests/test_index.py`
- [x] 2.4 Add the internal `IndexView.record(root_id, path)` accessor and remove `IndexView.page`; move `tests/test_index.py` and `tests/test_index_coordinator.py` assertions from `page` to `paths`/`record`/`stats`, and verify both files pass

## 3. MCP tool surface

- [x] 3.1 Register `get_media_stats(root_id)` in `media_server/server.py` returning `IndexView.stats` as JSON; verify in `tests/test_server.py` that it is listed, returns the expected shape, rejects an unknown root and does not leak absolute host paths in errors
- [x] 3.2 Remove the `list_indexed_media_files` and `list_media_files` tools and `MediaFileService.list_media_files`; update `tests/test_server.py` (tool list asserts neither name is offered) and `tests/test_filesystem.py` (drop listing tests, keep coverage of other service methods), and verify both pass
- [x] 3.3 Rewrite `tests/test_index_integration.py` to observe discovery, notifications and rename/move through `get_media_stats` and `get_file_info` instead of listing; verify with `uv run pytest tests/test_index_integration.py`
- [x] 3.4 Update `.claude/skills/verify/drive.py` to call `get_media_stats` in place of the listing tools, keeping the unknown-root and unsafe-root error checks on remaining tools; verify by running the verify skill's driver against the working tree

## 4. Documentation

- [x] 4.1 Update `README.md`: the tool list in "Media MCP server", the "Index MCP tools" section (replace the `list_indexed_media_files` description and example with `get_media_stats` and its JSON example, document the kind table and the 50-entry extension cap), the discovery paragraph that mentions "treating a listing as complete", and remove the `list_media_files` sentence; verify with `grep -n "list_media_files\|list_indexed_media_files" README.md` returning nothing

## 5. Integration check

- [x] 5.1 Run `uv run pytest` and `uv run mypy media_server` and verify both pass; run `openspec validate replace-file-listings-with-media-stats --strict` and verify it passes

## Workflow follow-up

- Archive the change after review, syncing the `media-file-index` spec.
