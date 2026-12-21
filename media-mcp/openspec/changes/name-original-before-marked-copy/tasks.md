# Tasks

## 1. Order of proposals

- [x] 1.1 In `media_server/normalization.py`, give names to files with a copy marker after the other files of a lookup batch. Verify with a test of `20240728_114232 1.heic` and `20240307_125603 (2).jpg` next to their originals.
- [x] 1.2 Document the rule in `README.md`.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.

## Workflow follow-up

- Rebuild the `media-mcp` container. Then check with `get_rename_candidates` that `2024/09/20240922_125741.mp4` is proposed as `20240922-125741.mp4` and `20240922_125741 1.mp4` as `20240922-125741-1.mp4`, and likewise for `20240922_132442`, and rename them.
