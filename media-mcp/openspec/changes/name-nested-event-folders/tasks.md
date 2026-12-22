# Tasks

## 1. Event folders at any depth

- [x] 1.1 In `media_server/normalization.py`, treat every folder below a root-level `yyyy/MM` folder as an event folder, keep only files directly in a year folder in the reserved zone, and update the refusal message. Verify with `tests/test_normalization.py` cases for candidates, proposed names with `-N` per folder, misplaced files, format fixes and `rename_media_file` two and four levels below `yyyy/MM`, and replace the tests that expect the reserved zone there.
- [x] 1.2 Document the rule in `README.md` and in the `rename_media_file` and `get_rename_candidates` descriptions.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.
- [x] 2.2 Run `find_format_fixes` over every path of the library and compare with main; report every new format fix.

## Workflow follow-up

- Update the zones described in `.claude/rules/media-rename-workflow.md` if it names the depth, rebuild the `media-mcp` container, wait for the first computation, and save a rename log before renaming the deeper files.
