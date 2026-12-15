# Tasks

## 1. Leading date rules

- [x] 1.1 In `media_server/normalization.py`, reduce a stem `nnn_d[-d].M.yyyy[_title]` to `nnn` when the capture day is in the written days (design D1, D2, D3). Verify with `tests/test_normalization.py` cases for both range ends, a single day, no title, days outside the range, another year, an impossible date, a title glued to the year and a title first.
- [x] 1.2 Verify that the proposed names are stable, that `20140815-133949.001_15-17.08.2014_Kazimierz.jpg` is a format fix that `required_name` accepts, and that a file in an event folder is proposed with the counter.
- [x] 1.3 Document the form in the `README.md` table and the `get_rename_candidates` description.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.

## Workflow follow-up

- Rebuild the `media-mcp` container. Then check with `get_rename_candidates` that `2014/08/Wycieczka Kazimierz/001_15-17.08.2014_Kazimierz.jpg` is proposed as `20140815-133949.001.jpg`.
