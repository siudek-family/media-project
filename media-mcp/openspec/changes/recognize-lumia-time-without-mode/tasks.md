# Tasks

## 1. Lumia time without a mode

- [x] 1.1 In `media_server/normalization.py`, leave out a stem of only `yyyyMMdd_HH_mm_ss` in the camera mode window. Verify with `tests/test_normalization.py` cases for `20161203_14_29_48.jpg`, both ends of the window, just outside it, more text after the time, an invalid time and a copy with a marker, and check that the proposed names are stable.
- [x] 1.2 Document the rule in `README.md` and the `get_rename_candidates` description.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.

## Workflow follow-up

- Rebuild the `media-mcp` container. Then check with `get_rename_candidates` that `2016/12/20161203_14_29_48.jpg` is proposed as `20161203-142951.jpg`, and rename it.
