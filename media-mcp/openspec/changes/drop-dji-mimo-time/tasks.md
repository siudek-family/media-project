# Tasks

## 1. DJI Mimo names

- [x] 1.1 In `media_server/normalization.py`, keep only the rest of a stem `dji_mimo_yyyyMMdd_HHmmss_rest` whose time is from ten seconds before the capture time to three seconds after it. Verify with `tests/test_normalization.py` cases for a photo and a video, both window edges, times outside the window, another day, digits after the time, an empty rest and the `dji_export_` prefix, and check that the proposed names are stable.
- [x] 1.2 Document the rule in `README.md` and the `get_rename_candidates` description.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.
- [x] 2.2 Run `find_format_fixes` over every path of the library and verify that the rule adds no format fixes (the 11 existing `-1.Pro.jpg` fixes in `2016/07/Eada Hiszpania` are the same on main).

## Workflow follow-up

- Rebuild the `media-mcp` container. Then check with `get_rename_candidates` that `2025/05/dji_mimo_20250531_190116_0_1748714238879_photo.jpg` is proposed as `20250531-190116.0_1748714238879_photo.jpg`, save a rename log and rename the photos.
