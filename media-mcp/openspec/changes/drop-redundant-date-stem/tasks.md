# Tasks

## 1. Short normalized name

- [x] 1.1 In `normalized_name`, return `{prefix}[-N]{ext.lower()}` when the extension is not empty and the normalized stem equals `f"{moment:%Y%m%d_%H%M%S}"` (design D1), and update its docstring; verify with `tests/test_normalization.py` cases for the spec scenarios: stem that repeats the capture date (`20261202_230315.JPG` → `20261202-230315.jpg`), collision (`20261202-230315-1.jpg`), stem date one second off, stems with more than the date, and no extension.
- [x] 1.2 Verify the list paths with `tests/test_normalization.py` cases: `build_lists` proposes `20261202-230315.jpg` for `2026/12/20261202_230315.jpg`; `find_format_fixes` lists `2026/12/20261202-230315.20261202_230315.jpg` as a fix to `20261202-230315.jpg` (design D3); and `2026/12/20261202-230315.jpg` is in no group.
- [x] 1.3 Verify `required_name` and `NameRule` (design D2) with `tests/test_normalization.py` cases: the rule for `20261202_230315.jpg` accepts `20261202-230315.jpg` and a free `20261202-230315-1.jpg`, refuses `20261202-230315.20261202_230315.jpg`, and `20261202-230315.jpg` itself is refused as a source.
- [x] 1.4 Add a `tests/test_server.py` case renaming `2026/12/20261202_230315.jpg` (capture 2026-12-02 23:03:15) to `20261202-230315.jpg` through `rename_media_file`, and verify it succeeds.

## 2. Documentation and checks

- [x] 2.1 Describe the short form in `README.md` (rename candidates and naming rules sections) and in the `get_rename_candidates` tool description in `server.py`; verify the README example names match the spec scenarios.
- [x] 2.2 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.

## Workflow follow-up

- Rebuild the `media-mcp` container, then check with `get_rename_candidates` that old-rule names appear as format fixes and phone-style names get short proposals.
- Archive the change after review.
