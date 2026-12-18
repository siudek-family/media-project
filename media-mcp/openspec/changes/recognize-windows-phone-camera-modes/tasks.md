# Tasks

## 1. Camera mode rule

- [x] 1.1 In `media_server/normalization.py`, accept an optional `WP_` before the camera mode day and time (design D1). Verify with `tests/test_normalization.py` cases for Pro and Selfie, a later save, another day and another word, a copy next to the renamed photo, and a format fix for the long stem.
- [x] 1.2 Start the camera mode window three seconds before the capture time (design D4). Verify with cases at -3 s and -4 s and the 2016 file `20160615_14_41_25_Pro.jpg`.
- [x] 1.3 Accept ` (N)` as a copy marker (design D5). Verify with cases alone, next to the original, after a camera mode, with another day, without a date and with a word in parentheses.
- [x] 1.4 Document the form in the `README.md` table and the `get_rename_candidates` description.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.

## Workflow follow-up

- Rebuild the `media-mcp` container. Then check with `get_rename_candidates` that `2016/04/WP_20160426_14_21_45_Pro.jpg` is proposed as `20160426-142146-1.Pro.jpg`, `2016/06/20160615_14_41_25_Pro.jpg` as `20160615-144128.Pro.jpg` and `2016/03/20160308_001 (2).jpg` as `20160308-083301.001.jpg`.
