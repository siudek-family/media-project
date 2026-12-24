# Tasks

## 1. Read the tags

- [x] 1.1 Request the four tags in `media_server/exiftool.py` and add the three fallbacks in `media_server/normalization.py`, with tests for each scenario and for an earlier tag winning, and verify `uv run pytest -q` passes
- [x] 1.2 List the new fallbacks in `README.md` wherever the date-tag order is described, and verify with `grep -n "CreationTime" README.md`

## 2. Verification

- [x] 2.1 Read one Nikon `.AVI`, one RIFF `.AVI` and one `.WAV` from the read-only library through the new code and verify the capture times equal those exiftool shows
- [x] 2.2 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy`, `openspec validate read-avi-wav-dates --strict` and `find_format_fixes` over the library paths (expected 0), and verify all pass
