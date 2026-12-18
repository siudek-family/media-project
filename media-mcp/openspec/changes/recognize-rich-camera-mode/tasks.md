# Tasks

## 1. Camera mode rule

- [x] 1.1 In `media_server/normalization.py`, add `Rich` to the camera modes. Verify with `tests/test_normalization.py` cases for a Rich photo, its `WP_` copy, another word that starts with Rich, and a ` (2)` version next to the photo and its copy.
- [x] 1.2 Document the mode in the `README.md` table and text and in the `get_rename_candidates` description.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.

## Workflow follow-up

- Rebuild the `media-mcp` container. Then check with `get_rename_candidates` that `2016/10/20161015_20_01_37_Rich.jpg` is proposed with the stem `Rich`, and rename the photo to the main name, the `WP_` copy to `-1` and the ` (2)` version to `-2`.
