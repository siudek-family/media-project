# Tasks

## 1. Leading date rule

- [x] 1.1 Add the pure helper from design D1–D4 to `media_server/normalization.py`, use it in `normalized_name` instead of the equality check (D5) and update the docstring; verify with `tests/test_normalization.py` cases for every naming scenario in the spec delta, and change the expectation for `20261202_230315_001.jpg` to `20261202-230315.001.jpg`.
- [x] 1.2 Verify the result is stable (D3) and that a kept space leads to one format fix (D7) with parametrized `tests/test_normalization.py` cases: for each example name with an extension and without a space after its date, the normalized name placed in its folder yields no format fix.
- [x] 1.3 Verify the list paths with `tests/test_normalization.py` cases: `build_lists` proposes `20061020-201154.DSCN1111.mov` for `2006/10/20061020_DSCN1111.MOV`, and `find_format_fixes` lists `2006/10/20061020-201154.20061020_DSCN1111.mov` as a fix to the same name.
- [x] 1.4 Verify `required_name` (D6) with a `tests/test_normalization.py` case: the rule for `20061020_DSCN1111.MOV` accepts `20061020-201154.DSCN1111.mov` and a free `20061020-201154-1.DSCN1111.mov`, and refuses `20061020-201154.20061020_DSCN1111.mov`.
- [x] 1.5 Add a `tests/test_server.py` case that renames `2006/10/20061020_DSCN1111.MOV` (capture 2006-10-20 20:11:54) to `20061020-201154.DSCN1111.mov` through `rename_media_file`, and verify it succeeds.
- [x] 1.6 Describe the rule in the `README.md` naming sections (including the `20200512_143015_001.jpg` example, which no longer keeps its date) and in the `get_rename_candidates` description in `server.py`; verify the example names match the spec scenarios.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.

## Workflow follow-up

- Rebuild the `media-mcp` container, then check with `get_rename_candidates` that `2006/10/20061020_DSCN1111.MOV` is proposed as `20061020-201154.DSCN1111.mov`.
- Archive the change after review.
