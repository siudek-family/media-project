# Tasks

## 1. Knowledge command and event modules

- [x] 1.1 Rename `knowledge/messages.py` to `knowledge/commands.py`. Rename observation inputs as reports and use `KnowledgeCommand` and `KnowledgeEvent` in the write path, with concrete types qualified by `commands` or `events`. Remove flat re-exports, migrate existing callers and test fixtures, and update the package docstring. Verify no `knowledge.messages` or `KnowledgeMessage` references remain and run `uv run pytest tests/test_knowledge.py` to check decisions, event order, and notifications.

## 2. Filesystem coordinator naming

- [x] 2.1 Rename the module and class to `media_filesystem_coordinator.py` and `MediaFilesystemCoordinator`; update server wiring, test imports and names, and descriptions of the worker role. Preserve scheduling, reconciliation behavior, and error handling. Verify old module and class references are gone from source and tests, then run `uv run pytest tests/test_media_filesystem_coordinator.py tests/test_light_pass.py tests/test_server.py` after renaming the coordinator test module.

## 3. Integration checks

- [x] 3.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, and `uv run mypy` to verify import and typing consistency across the refactor.
