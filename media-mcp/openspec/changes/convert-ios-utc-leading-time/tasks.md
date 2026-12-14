# Tasks

## 1. Leading date rules

- [x] 1.1 In `media_server/normalization.py`, read a leading `yyyyMMdd_HHmmssfff_iOS` as UTC, convert it to the zone and judge it like `yyyyMMdd_HHmmss` (design D1, D3). Verify with `tests/test_normalization.py` cases for winter, summer, midnight, a second off, a rest after `_iOS`, an hour off, a UTC zone, six digits only and an impossible date.
- [x] 1.2 Add the `zone` parameter to the naming functions and move `DEFAULT_TIMEZONE` to `normalization.py` (D2); pass the configured zone in `rename_candidates.py` and `server.py`.
- [x] 1.3 Verify that the proposed names are stable, that `20130121-160239.20130121_150239000_iOS.jpg` is a format fix that `required_name` accepts, and that `build_lists` proposes `20130121-160239.jpg` in Europe/Warsaw but not in UTC.
- [x] 1.4 Document the form in the `README.md` table and the `get_rename_candidates` description.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.

## Workflow follow-up

- Rebuild the `media-mcp` container. Then check with `get_rename_candidates` that `2010/03/20100320_105157000_iOS.jpg` is proposed as `20100320-115157.jpg` and `2013/01/20130121_150239000_iOS.jpg` as `20130121-160239.jpg`.
