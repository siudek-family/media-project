# Tasks

## 1. Six seconds and the compact form

- [x] 1.1 In `media_server/normalization.py`, confirm the start in an Android video or voice recording name within six seconds, read `yyyyMMddHHmmss` as a start of recording, and judge a leading `yyyyMMddHHmmss` as `yyyyMMdd_HHmmss` in the stem. Verify with `tests/test_normalization.py` cases from the real files of 2022/12, 2023/05, 2023/07 and 2023/10, the six-second edge, seven seconds before and after, a file half a minute off, a compact name followed by a digit and the trip cases moved to seven seconds.
- [x] 1.2 Document the rule in `README.md` and the `get_rename_candidates` description.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.
- [x] 2.2 Run `find_format_fixes` over every path of the library and verify that the rule adds no format fixes.

## Workflow follow-up

- Rebuild the `media-mcp` container. Then check with `get_rename_candidates` that `2022/12/20221224_195223.mp4`, `2023/02/20230226_184904.mp4`, `2023/04/20230423_155732.mp4`, `2023/05/20230507_154238.mp4`, `2023/05/20230520_115219.mp4`, `2023/05/20230522_115722.mp4`, `2023/07/20230719225127.mp4`, `2023/10/20231007_134558.mp4` and `2023/12/20231224_132222.mp4` are proposed with the time in their names, and `2023/06/20230610211848.mp4` and `2023/06/20230610_215502.mp4` as `20230610-211848.mp4` and `20230610-215502.mp4` at UTC+03:00; save a rename log and rename them.
