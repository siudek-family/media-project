# Tasks

## 1. Time tolerance

- [x] 1.1 In `media_server/normalization.py`, accept a leading day and full time from ten seconds before the capture time. Verify with `tests/test_normalization.py` cases at -10 s and -11 s, the Mi Note 10 Pro names `20200318_200837.jpg` and `20200324_135207.jpg`, a case across midnight, and the `yyyy-MM-dd HH.mm.ss`, `data-…` and `_iOS` forms at -11 s.
- [x] 1.2 Document the window in `README.md` and the `get_rename_candidates` description.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.

## Workflow follow-up

- Rebuild the `media-mcp` container. Then check with `get_rename_candidates` that `2020/03/20200318_200837.jpg` is proposed as `20200318-200840.jpg`, and rename the 22 held Mi Note 10 Pro photos.
