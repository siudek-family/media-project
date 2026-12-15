# Tasks

## 1. Leading date rules

- [x] 1.1 In `media_server/normalization.py`, leave out a leading `yyyyMMdd_HH_mm_ss_` before `Selfie`, `Pro` or `Smart` saved from one second before to two minutes after the capture time (design D1, D2). Verify with `tests/test_normalization.py` cases for each mode, both window ends, a later save, another day, another word and a suffix after the mode.
- [x] 1.2 Judge a leading `yyyyMMdd HH.mm.ss` as `yyyyMMdd_HHmmss` (design D3). Verify with cases for a match, a rest of the stem, a later time and another day, and a format fix for the long stem.
- [x] 1.3 In `normalized_name`, leave out a trailing copy marker together with a leading date (design D4). Verify with cases next to the original, alone, with a mode, with another day, without a date and with a lone day, and that `required_name` accepts `-1` next to the renamed original.
- [x] 1.4 Document the forms in the `README.md` table and the `get_rename_candidates` description.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.

## Workflow follow-up

- Rebuild the `media-mcp` container. Then check with `get_rename_candidates` that `2014/10/20141023_21_02_02_Selfie.jpg` is proposed as `20141023-210152.Selfie.jpg`, `2013/10/20131031 19.46.52.jpg` as `20131031-194651.jpg` and `2014/10/20141026_006 1.jpg` as `20141026-094654-1.006.jpg`.
