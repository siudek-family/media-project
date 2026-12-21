# Tasks

## 1. Android prefix before a copy marker

- [x] 1.1 In `media_server/normalization.py`, let `_FULL_TIME_COPY` start with an optional `IMG_` or `VID_`. Verify with `tests/test_normalization.py` cases of the real Cyprus files (copy next to the original, capture a second after the name, video with whitespace marker, only version) and of a leading zero and a time outside the window.
- [x] 1.2 Document the rule in `README.md` and the `get_rename_candidates` description.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.
- [x] 2.2 Run `find_format_fixes` over every path of the library and verify that the rule adds no format fixes.

## Workflow follow-up

- Rebuild the `media-mcp` container. Then check with `get_rename_candidates` that the six `IMG_…_1.jpg` photos and `VID_20230612_053228 1.mp4` in `2023/06/Cypr Asia` get `-1` names, save a rename log and rename them.
