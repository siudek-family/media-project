# Tasks

## 1. Leading date rules

- [x] 1.1 In `media_server/normalization.py`, replace the Dropbox pattern with the list of other forms from design D1, with the seconds ending the number (D2). Update the docstring. Verify with `tests/test_normalization.py` cases for every scenario of the added requirement and for `2010-08-28 17.59.385.jpg`.
- [x] 1.2 Verify that every proposed name is stable, that `20111116-230040.IMG_20111116_230041.jpg` and `20111106-175059.data-2011-11-6-17-50-58.3gp` are format fixes that `required_name` accepts, and that `build_lists` proposes `20111116-230040.jpg`.
- [x] 1.3 Change the `IMG_` example of a stem with more than the date to `Foto_20261202_230315.jpg` in the tests and the spec.
- [x] 1.4 Document the new forms in the `README.md` table of leading-date examples and in the `get_rename_candidates` description in `server.py`.

## 2. Integration checks

- [x] 2.1 Run `uv run ruff check media_server tests`, `uv run ruff format --check media_server tests`, `uv run mypy` and `uv run pytest`, and verify all pass.

## Workflow follow-up

- Archive `recognize-more-date-prefixes`, then `tolerate-one-second-in-leading-time`, before this change.
- Rebuild the `media-mcp` container. Then check with `get_rename_candidates` that the seven matching `2011/11` files get names without a stem and `IMG_20111116_230048.jpg`, two seconds off, keeps its stem.
