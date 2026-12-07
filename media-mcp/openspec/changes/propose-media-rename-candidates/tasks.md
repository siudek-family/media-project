# Tasks

## 1. Dependencies and configuration

- [x] 1.1 Install `libimage-exiftool-perl` via apt in `media-mcp/Dockerfile` and in the dev container (`.devcontainer/`), and add the `tzdata` package to `pyproject.toml` and `uv.lock`; verify `exiftool -ver` runs in the rebuilt dev container and the image, and `uv sync --locked` succeeds
- [x] 1.2 Accept an optional top-level `timezone` in `parse_media_configuration` (IANA name validated with `zoneinfo`, default `Europe/Warsaw`) and expose it on `MediaConfiguration`; verify with `tests/test_config.py` cases for the default, a valid zone, an unknown zone and a non-string value (`uv run pytest tests/test_config.py`)
- [x] 1.3 Document `timezone` in `media-mcp/README.md` next to the other configuration keys; verify the documented example parses with `parse_media_configuration`

## 2. Spike: exiftool tag groups

- [x] 2.1 Run the D3 exiftool command on sample JPEG, HEIC, iPhone MOV, Android MP4, MTS, PNG and a stripped WhatsApp JPEG, and record the `-G1` keys each tag comes back under in design.md D3; verify that every tag in the spec's priority order maps to a recorded key, or is noted as absent

## 3. Path selection, date parsing and naming

- [x] 3.1 Add a pure module (e.g. `media_server/normalization.py`) with the candidate path filter (D2), tag-priority date selection, zero/invalid date rejection and UTC conversion for QuickTime tags (D4); verify with `tests/test_normalization.py` covering every scenario of "Rename candidates are selected by path", "Capture date comes from embedded metadata with ordered fallbacks" and "Capture time is expressed in local time"
- [x] 3.2 Add proposed-name building (24-hour time, lower-case final extension, lowest free `-N` suffix against folder names and names already proposed in the run) and month-mismatch classification with expected folder; verify with `tests/test_normalization.py` cases for the "Proposed name format" and "misplaced" scenarios
- [x] 3.3 Add the list builder that walks sorted candidates, uses a metadata lookup callback, fills both lists to 10, sets `truncated` on an 11th qualifying file and stops when both are truncated; verify with tests using a fake lookup that counts calls (stops early, deterministic order, files without dates are in neither list)

## 4. exiftool client and metadata cache

- [x] 4.1 Implement the persistent `-stay_open` client (lazy start, batched `-execute`, per-batch timeout, restart on crash or timeout, shutdown) returning raw tag dicts per path; verify with tests against real exiftool on generated fixtures (`exiftool -DateTimeOriginal=... ` on a tiny JPEG), plus a test that a missing binary raises a dedicated unavailable error
- [x] 4.2 Add pre-read safety checks (confinement, `lstat` regular file, no link components, reject `\n`/`\r` in paths) and the in-memory cache keyed by (root, path) and validated by size and mtime, with purge of unindexed paths; verify with tests that a link candidate is skipped and an unchanged file is not read twice

## 5. Candidate worker and index integration

- [x] 5.1 Add a revision-change signal to `IndexView.publish` and pass-end activity, and a `CandidateWorker` thread that debounces (≈2 s, max 10 s), skips roots never verified in this process and recomputes lists from a key snapshot (D1); verify with `tests/test_candidate_worker.py` using a fake exiftool client: lists appear after the first verified pass, are recomputed after a published change, and none are computed while the first pass runs
- [x] 5.2 Start and stop the worker and the exiftool process in the server lifespan after the index coordinator; verify with a lifecycle test that shutdown stops both and leaves no exiftool process running

## 6. MCP tool

- [x] 6.1 Register `get_rename_candidates(root_id)` in `server.py` returning the D8 JSON (states `pending`/`computing`/`ready`/`unavailable`, `current`, `verified`, both lists and truncation flags); verify in `tests/test_server.py` that it is listed, rejects an unknown root, reports `unavailable` when exiftool is missing while other tools work, and never contains absolute host paths
- [x] 6.2 Document the tool in `media-mcp/README.md` (selection rules, tag priority, time zone handling, misplaced list, read-only nature, exiftool requirement); verify the README describes every field returned by the tool
- [x] 6.3 Extend `.claude/skills/verify/drive.py` to call `get_rename_candidates` on a sandbox root containing a dated JPEG in `yyyy/MM`, a misplaced one and a normalized one; verify by running the verify skill's driver against the working tree

## 7. Integration

- [x] 7.1 End-to-end test in `tests/test_index_integration.py`: create files with real EXIF dates, wait for the verified pass, assert both lists via the MCP tool, rename a candidate with `rename_media_file` to its proposed name and assert it leaves the list after the notification-driven recomputation; verify with `uv run pytest tests/test_index_integration.py`

## 8. Partial results and early stop

- [x] 8.1 Publish partial lists during a root's first computation and stop the walk after the batch in which both lists became truncated, without reporting totals; verify with `tests/test_normalization.py` (early stop, every candidate read while a list is not truncated, progress after each batch) and `tests/test_candidate_worker.py` (partial results while the first computation runs)
- [x] 8.2 Document the early stop in `media-mcp/README.md`
