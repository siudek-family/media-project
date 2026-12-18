# Tasks

## 1. Time tolerance

- [x] 1.1 In `media_server/normalization.py`, accept a leading day and full time from two seconds before the capture time. Verify with `tests/test_normalization.py` cases at -2 s and -3 s, the Lenovo names `20170422_085713.jpg` and `IMG_20170422_134726.jpg`, and the `yyyy-MM-dd HH.mm.ss`, `data-…` and `_iOS` forms at -3 s.
- [x] 1.2 Document the window in `README.md` and the `get_rename_candidates` description.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.

## Workflow follow-up

- Rebuild the `media-mcp` container. Then check with `get_rename_candidates` that `2017/04/20170422_085713.jpg` is proposed as `20170422-085715.jpg`, and rename the four held Lenovo photos.
