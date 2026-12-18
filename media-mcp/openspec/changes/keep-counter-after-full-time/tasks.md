# Tasks

## 1. Counter after a full time

- [x] 1.1 In `media_server/normalization.py`, keep a counter in parentheses right after a matching full time without the day, the time and the parentheses. Verify with `tests/test_normalization.py` that `20180830_082214(0).jpg` becomes `20180830-082214.0.jpg`, text after the counter is kept, and a time that differs or parentheses without digits keep the stem.
- [x] 1.2 Document the rule in `README.md` and the `get_rename_candidates` description.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.

## Workflow follow-up

- Rebuild the `media-mcp` container. Then check with `get_rename_candidates` that `2018/08/20180830_082214(0).jpg` is proposed as `20180830-082214.0.jpg`, and rename it.
