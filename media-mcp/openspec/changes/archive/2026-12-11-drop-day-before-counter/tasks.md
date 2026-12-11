# Tasks

## 1. Leading day rule

- [x] 1.1 In `media_server/normalization.py`, let `without_matching_date` accept the day as `yyyyMMdd` or `ddMMyyyy` (design D1), including in the day-range check. Update its docstring. Verify with parametrized `tests/test_normalization.py` cases for every `ddMMyyyy` scenario in the spec delta: `04082008.jpg`, `04082008_DSCN1111.jpg`, a different day and a space after the day.
- [x] 1.2 Add the counter-in-parentheses step from design D2. Verify with `tests/test_normalization.py` cases for `20080805(002).jpg`, `04082008(002).jpg`, `20080805(002)_plaza.jpg`, `20080805(kopia).jpg` and a counter after a day that differs. Also run the existing `20061020DSCN1111` and `20061020.DSCN1111` cases unchanged.
- [x] 1.3 Verify stability (design D3) with a parametrized `tests/test_normalization.py` case: for each new example with an extension, the normalized name placed in its folder yields no format fix.
- [x] 1.4 Verify the list paths with `tests/test_normalization.py` cases:
  - `build_lists` proposes `20080805-181558.002.jpg` for `2008/08/20080805(002).jpg`.
  - `find_format_fixes` lists `2008/08/20080805-181558.20080805(002).jpg` as a fix to the same name.
  - `required_name` for `20080805(002).jpg` accepts `20080805-181558.002.jpg` and refuses `20080805-181558.20080805(002).jpg`.
- [x] 1.5 Add a `tests/test_server.py` case that renames `2008/08/04082008(002).jpg` (capture 2008-08-04 21:09:07) to `20080804-210907.002.jpg` through `rename_media_file`, and verify it succeeds.
- [x] 1.6 Document the rule in the `README.md` table of leading-date examples (add rows for `ddMMyyyy` and for a counter in parentheses) and in the `get_rename_candidates` description in `server.py`. Verify the example names match the spec scenarios.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.

## Workflow follow-up

- Rebuild the `media-mcp` container. Then check with `get_rename_candidates` that `2008/08/20080805(002).jpg` is proposed as `20080805-181558.002.jpg` and `2008/08/04082008(002).jpg` as `20080804-210907.002.jpg`.
- Archive the change after review, together with or after `prefer-xmp-date-created`.
