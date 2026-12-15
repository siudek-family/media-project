# Tasks

## 1. Leading date rules

- [x] 1.1 In `media_server/normalization.py`, leave out a leading `WP_yyyyMMdd_HH_mm_ss_` before `SmartShoot` when its time is from one second before the capture time to a minute after it (design D1, D2, D3). Verify with `tests/test_normalization.py` cases for the bounds, a rest after `SmartShoot`, another day, the `_Pro` form and an invalid time.
- [x] 1.2 Verify that the proposed names are stable, that `20130727-165947.WP_20130727_17_00_11_SmartShoot.jpg` is a format fix that `required_name` accepts, and that two photos of one second get a `-1` suffix.
- [x] 1.3 Document the form in the `README.md` table and the `get_rename_candidates` description.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.

## Workflow follow-up

- Rebuild the `media-mcp` container. Then check with `get_rename_candidates` that `2013/07/WP_20130727_17_00_11_SmartShoot.jpg` is proposed as `20130727-165947.SmartShoot.jpg`.
