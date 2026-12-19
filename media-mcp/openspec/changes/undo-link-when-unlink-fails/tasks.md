# Tasks

## 1. Failed removal of the old name

- [x] 1.1 In `media_server/filesystem.py`, remove the new name again when the old name cannot be removed after linking, and fail with a message to try again; when that also fails, fail with a message naming the name to remove by hand. Verify with `tests/test_filesystem.py` cases for both failures.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.

## Workflow follow-up

- Rebuild the `media-mcp` container.
