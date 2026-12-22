# Tasks

## 1. Compact camera copies

- [x] 1.1 In `media_server/normalization.py`, keep the stem `IMGyyyyMMddHHmmss` or `VIDyyyyMMddHHmmss` without a copy marker after it when its time is from ten seconds before the capture time to three seconds after it, and sort such a file as a marked copy. Verify with `tests/test_normalization.py` cases for photos and videos, both window edges, times outside the window, another day, a counter with a leading zero and extra digits.
- [x] 1.2 Document the rule in `README.md`.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.
- [x] 2.2 Run `find_format_fixes` over every path of the library (64,776) and verify that no new format fixes appear against main (0 on both).

## Workflow follow-up

- Rebuild the `media-mcp` container. Then check with `get_rename_candidates` that the three copies in 2025/03 are proposed as `-1` next to their originals, save a rename log and rename them.
