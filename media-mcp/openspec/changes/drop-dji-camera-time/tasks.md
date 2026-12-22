# Tasks

## 1. DJI camera names

- [x] 1.1 In `media_server/normalization.py`, keep only the rest of a stem `DJI_yyyyMMddHHmmss_rest` whose time is from ten seconds before the capture time to three seconds after it. Verify with `tests/test_normalization.py` cases for a video and a photo, both window edges, times outside the window, another day, digits after the time, an empty rest, a stem with no rest and that the proposed names are stable.
- [x] 1.2 Document the rule in `README.md` and the `get_rename_candidates` description.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.
- [x] 2.2 Run `find_format_fixes` over every path of the library and verify that the only new format fixes (28 against 26 on main) are the two already renamed `DJI_20260301144447_0002_D.JPG` and `DJI_20260301144501_0003_D.JPG` photos.

## Workflow follow-up

- Rebuild the `media-mcp` container. Then check with `get_rename_candidates` that the DJI videos are proposed without the repeated time, save a rename log and rename them, and fix the two photos listed in `format_fixes`.
