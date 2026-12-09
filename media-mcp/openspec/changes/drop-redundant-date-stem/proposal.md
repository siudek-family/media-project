# Proposal

## Why

Phones and many cameras already name files after their capture time as `yyyyMMdd_HHmmss.<ext>`, for example `20261202_230315.jpg`. The normalized name keeps the original stem after the date prefix, so such a file becomes `20261202-230315.20261202_230315.jpg`: the same date and time twice, differing only in `_` versus `-`. The second copy adds nothing and makes the library harder to read.

## What Changes

- When a file's normalized stem is exactly its own name date written as `yyyyMMdd_HHmmss` (the same date and time as the prefix, with `_` where the prefix has `-`), the normalized name drops the stem: `yyyyMMdd-HHmmss[-N].<lower-case ext>`. `20261202_230315.JPG` captured at 2026-12-02 23:03:15 is proposed as `20261202-230315.jpg`.
- When the stem's date differs from the date used for the name (for example a camera clock that is off), the stem is kept as today: `20261202-230316.20261202_230315.jpg`. Stems with anything more, such as `20261202_230315_001` or `IMG_20261202_230315`, are kept too.
- The rule is part of the normalized name, so it applies everywhere that name is used: rename proposals, format fixes and the names `rename_media_file` accepts. A file already renamed under the old rule, such as `20261202-230315.20261202_230315.jpg`, becomes a format fix to `20261202-230315.jpg`.
- A file with the short name is left as it is afterwards: a date prefix followed only by an extension is already never listed and never renamed, and that does not change.
- A name without an extension (`20261202_230315`) is not shortened, since the result would have nothing after the prefix.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: a new requirement gives files whose stem repeats the name date a short normalized name, used by proposals, format fixes and `rename_media_file`.

## Impact

- `media_server/normalization.py`: `normalized_name` produces the short form; `NameRule` accepts its `-N` variants.
- `media_server/server.py`: `get_rename_candidates` tool description mentions the short form.
- `tests/test_normalization.py`, `tests/test_server.py`: new cases.
- `README.md`: naming section.
- Existing names renamed under the old rule appear as format fixes after the next computation of the lists.
