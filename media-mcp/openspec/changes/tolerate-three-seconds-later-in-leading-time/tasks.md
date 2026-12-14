# Tasks

## 1. Leading date window

- [x] 1.1 In `media_server/normalization.py`, set `_TIME_TOLERANCE` to the offsets −1 through +3 (design D1), and update its comment and the `without_matching_date` docstring. Verify with `tests/test_normalization.py` cases for every new scenario of the modified requirements: `201157` and `201153` at 20:11:54, `20061021_000002_x` at 23:59:59, `IMG_20111116_230049` at 23:00:46, `2010-08-27 17.19.28` at 17:19:25.
- [x] 1.2 Move the examples of a differing time outside the window (design D3) in `tests/test_normalization.py`: `201156` becomes `201158` (in the leading-date cases, `20061020_201156.1.jpg`, and the space cases `20061020_201156 001.jpg` and `20061020 201156.jpg`), `20061021_000001_x` becomes `20061021_000003_x`, `IMG_20111116_230042` becomes `IMG_20111116_230044`, and `2010-08-27 17.19.27` becomes `17.19.29`. Add `201152`, `2010-08-27 17.19.23` and `data-2011-11-6-17-50-57` at 17:50:59 as kept stems. Verify that `uv run pytest tests/test_normalization.py` passes, including the stability tests for every new example.
- [x] 1.3 Verify the list paths: `find_format_fixes` lists `2006/10/20061020-201154.20061020_201157_001.jpg` as a fix to `20061020-201154.001.jpg`, and `required_name` accepts that name.
- [x] 1.4 Document the window in the `README.md` table of leading-date examples (rows for a time one second off and for a time that differs, moving `20.11.56` and `201156` to examples outside the window) and in the paragraph that explains the tolerance, and in the `get_rename_candidates` description in `server.py`. Verify that no "one second" wording about the tolerance is left with `grep -rn -i "one second" README.md media_server`.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.

## Workflow follow-up

- Rebuild the `media-mcp` container. Then check with `get_rename_candidates` that files whose leading time is two or three seconds later than the capture time are proposed without the repeated date.
