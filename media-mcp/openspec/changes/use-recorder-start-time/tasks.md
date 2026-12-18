# Tasks

## 1. Recording start

- [x] 1.1 In `media_server/normalization.py`, let `capture_date` use the start time written in an `.m4a` name `yyyy-MM-dd-HHmmss` when the converted QuickTime date minus `Duration` is within three seconds, or the date itself is from 60 seconds before to three seconds after it. Verify with `tests/test_normalization.py` cases from the six real files of 2018/09, a missing length, an upper-case extension, a date too early or too late, another extension, an invalid day and another prefix.
- [x] 1.2 Judge a leading `yyyy-MM-dd-HHmmss` like `yyyyMMdd_HHmmss`. Verify that `2018-09-08-120331.m4a` becomes `20180908-120331.m4a` at its start and keeps its stem at its end time.
- [x] 1.3 Document the rule in `README.md` and the `get_rename_candidates` description.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.

## Workflow follow-up

- Rebuild the `media-mcp` container. Then check with `get_rename_candidates` that the six recordings in `2018/09` are proposed as `20180908-120331.m4a`, `20180908-123047.m4a`, `20180909-105216.m4a`, `20180909-194539.m4a`, `20180915-113416.m4a` and `20180918-092716.m4a`, and rename them.
