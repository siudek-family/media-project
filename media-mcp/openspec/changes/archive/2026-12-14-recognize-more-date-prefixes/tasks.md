# Tasks

## 1. Leading date rules

- [x] 1.1 In `media_server/normalization.py`, add the dashed date-and-time translation from design D1 to `without_matching_date`, returning the original stem when nothing is left out. Update its docstring. Verify with parametrized `tests/test_normalization.py` cases for every scenario of the first requirement in the spec delta: `2010-08-28 17.59.38.jpg`, `2010-08-28 17.59.38_DSCN1111.jpg`, the one-second difference, a day that differs, and `2010-08-28.jpg` and `2010-08-28 Wakacje.jpg` without a time.
- [x] 1.2 Add the dot counter from design D2. Verify with `tests/test_normalization.py` cases for `20100826.2.JPG`, `26082010.3.jpg`, `20100826.DSCN1111.jpg`, `20100826.2_kopia.jpg` and a day that differs. Also run the existing `20061020.DSCN1111` case unchanged.
- [x] 1.3 Verify stability (design D4) with a parametrized `tests/test_normalization.py` case: for each new example with an extension, the normalized name placed in its folder yields no format fix.
- [x] 1.4 Verify the list paths with `tests/test_normalization.py` cases:
  - `find_format_fixes` lists `2010/08/20100828-175938.2010-08-28_17.59.38.jpg` as a fix to `20100828-175938.jpg`, and `2010/08/20100826-183504.20100826.2.jpg` as a fix to `20100826-183504.2.jpg`.
  - `required_name` for `20100826.2.JPG` accepts `20100826-183504.2.jpg` and refuses `20100826-183504.20100826.2.jpg`.
- [x] 1.5 Add a `tests/test_server.py` case that renames `2010/08/2010-08-28 17.59.38.jpg` (capture 2010-08-28 17:59:38) to `20100828-175938.jpg` through `rename_media_file`, and verify it succeeds.
- [x] 1.6 Document both forms in the `README.md` table of leading-date examples and in the `get_rename_candidates` description in `server.py`. Verify the example names match the spec scenarios.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.

## Workflow follow-up

- Rebuild the `media-mcp` container. Then check with `get_rename_candidates` that `2010/08/2010-08-28 17.59.38.jpg` is proposed as `20100828-175938.jpg` and `2010/08/20100826.2.JPG` as `20100826-183504.2.jpg`.
- Archive the change after review.
