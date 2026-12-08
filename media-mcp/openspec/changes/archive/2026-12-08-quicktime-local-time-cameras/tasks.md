# Tasks

## 1. Configuration

- [x] 1.1 Add the frozen dataclass `LocalTimeCamera(make, model)` with values normalized by `strip().casefold()` (design D2) and a `local_time_cameras: frozenset[LocalTimeCamera]` field, empty by default, to `MediaConfiguration`; verify with `uv run mypy`.
- [x] 1.2 Parse the optional `quicktime_local_time` key in `config.py` (design D4): accept it in the key set and error message, reject a non-list, non-object entries, missing or extra keys, and empty or non-string values with a `MediaConfigurationError` naming the key; verify with new cases in `tests/test_config.py` for absent, valid and each malformed shape.
- [x] 1.3 Carry the set from `load_media_service` to the service, as `timezone` is carried, and verify with a `tests/test_config.py` case that loads a config file with the key.

## 2. Reading make and model

- [x] 2.1 Add `-Make` and `-Model` to the exiftool common arguments (design D1); extend `test_client_reads_date_tags_under_g1_keys` in `tests/test_exiftool.py` with a test MOV whose make and model are written by `write_mp4`/`write_tags`, and verify the expected `group:Make` and `group:Model` keys appear.

## 3. Capture date for listed cameras

- [x] 3.1 Give `capture_date` a `local_cameras` parameter (design D3): match any key whose tag part is `Make` and any whose tag part is `Model` against the set, and when the file matches, use `QuickTime:CreateDate` and `TrackN:MediaCreateDate` as written; verify with `tests/test_normalization.py` cases for the spec scenarios: listed camera keeps `2006:12:31 23:52:57`, `MediaCreateDate` fallback, case and whitespace, unlisted model or missing make converted, and Keys/EXIF tags unaffected.
- [x] 3.2 Pass the set into `CaptureDateReader` in `server.py` and use it in both `read` and `capture_date_of`; verify with a `tests/test_exiftool.py` reader test that a real MOV from a listed camera gets its date as written and one from an unlisted camera is converted.
- [x] 3.3 Verify through the server that a listed-camera video dated `2006:12:31 23:52:57` in `2006/12` gets proposal `20061231-235257.<stem>.mov`, is not misplaced, and that `rename_media_file` accepts that name: add a case to `tests/test_index_integration.py` or `tests/test_server.py`.

## 4. Documentation and checks

- [x] 4.1 Document `quicktime_local_time` in `README.md` (configuration step and the "Rename candidates" time paragraph): format, matching rule, how to find the values with `exiftool -a -G1 -s -Make -Model <file>`, and the consequence of listing a camera that stores UTC; verify the example JSON parses with `parse_media_configuration`.
- [x] 4.2 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.

## Workflow follow-up

- The user adds their camera to `media_server/config.json` with the values reported by `exiftool -a -G1 -s -Make -Model DSCN1853.MOV`, rebuilds the `media-mcp` container, and checks that `2006/12/DSCN1853.MOV` leaves the misplaced list.
- Archive the change after review.
