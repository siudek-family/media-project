# Tasks

## 1. Introduce `MediaRoots`

- [x] 1.1 Create `media_server/media_roots.py` with a frozen `MediaRoots` class (`__init__`, `parse`, `ids`, `paths`, `resolve`, `validate`, `bindings`) per design.md, importing only `media_server.errors` and `media_server.paths`; move the root checks from `MediaFileService._get_root` and `parse_media_configuration` with identical error messages. Verify with new unit tests in `tests/test_media_roots.py` covering parse errors, empty set, unknown id, relative path, missing directory, file-not-directory and sorted `ids()`.

## 2. Use `MediaRoots` in configuration

- [x] 2.1 Change `MediaConfiguration.media_roots` to `MediaRoots` and make `parse_media_configuration` delegate to `MediaRoots.parse`; update `validate_index_location` to use `roots.paths()`. Verify `tests/test_config.py` passes after updating assertions that compared `media_roots` to a dict.

## 3. Use `MediaRoots` in `MediaFileService`

- [x] 3.1 Change `MediaFileService.__init__` to take `roots: MediaRoots`; replace `_get_root` and `_media_roots` usage with `MediaRoots` calls, keeping `configured_roots`, `index_root_bindings` and `validate_configuration` as delegations; update `load_media_service`. Verify `tests/test_filesystem.py` passes after wrapping service construction in `MediaRoots(...)`.
- [x] 3.2 Update remaining direct constructions in `tests/test_server.py` and `tests/test_index_coordinator.py` to pass `MediaRoots(...)`. Verify those test modules pass.

## 4. Integration check

- [x] 4.1 Run the full suite (`uv run --locked --extra dev pytest`) and `uv run --locked python -c "import media_server.server"` to confirm no failures and no import cycle; confirm `grep -rn "_media_roots\|_get_root" media_server` returns nothing.
