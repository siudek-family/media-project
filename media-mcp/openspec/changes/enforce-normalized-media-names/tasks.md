# Tasks

## 1. Zones and normalized names

- [x] 1.1 Add `zone(relative_path)` and `allowed_months` to `normalization.py` per design D1, and verify with unit tests in `tests/test_normalization.py` covering every path in the "Dated folder zones" and "Allowed capture months per folder" scenarios, including `2003/13/a.jpg` having no rule and the December-to-January rollover
- [x] 1.2 Implement the mojibake repair per design D3 and verify unit tests for the "Mis-decoded UTF-8 names are repaired" scenarios: `Å¼Ã³Å‚w`, the U+0081 `Łódź` case, and the unchanged `IMG_1234`, `Café`, `żółw` and U+FFFD stems
- [x] 1.3 Implement stem normalization (repair, NFC, strip, whitespace runs to `_`) per design D2 and verify unit tests for the "Normalized stem" scenarios, including a no-break space, `Â` plus U+00A0 mojibake and an empty stem
- [x] 1.4 Replace `_name_parts` and `proposed_name` with `normalized_name` and add `prefix_date`, per design D1, and verify the "Normalized file name" scenarios, including the collision suffix, a file not colliding with itself under case folding, and a prefix such as `20031399-000000.` being treated as no date

## 2. Candidate lists

- [x] 2.1 Extend `candidate()` and `Candidate` to event folders and make proposals use `normalized_name`, and verify updated `tests/test_normalization.py` cases for "Rename candidates are selected by path" and "Proposed name format", including the spaces-and-mojibake proposal
- [x] 2.2 Report misplaced files with `allowed_months` for event folders and add prefixed files whose prefix month is not allowed with `source_tag` `"filename"`, per design D8, and verify unit tests for the three misplaced scenarios
- [x] 2.3 Add the path-only format-fix pass with its first 10 entries and total count, published before the metadata walk and kept when exiftool is unavailable, per design D8, and verify unit tests plus a `tests/test_candidate_worker.py` case where format fixes are returned during the first walk and with a failing exiftool
- [x] 2.4 Extend the `get_rename_candidates` response with `format_fixes`, `format_fixes_truncated` and `format_fixes_total` per design D9, update the tool docstring, and verify with `tests/test_server.py`
- [x] 2.5 Update the README "Rename candidates" section (zones, normalized name rules, event folders, format fixes, the 10 + 10 + 10 bound in the introduction) and verify that its examples match the unit-test expectations

## 3. Enforcing names in rename_media_file

- [x] 3.1 Add `capture_date_of(root_id, relative_path)` to `CaptureDateReader`, using live size and mtime and the shared cache, per design D5, and verify unit tests for a cache hit without exiftool, a miss that reads one file and fills the cache, and identical `modified_at` formatting between live and index records
- [x] 3.2 Make case-only renames succeed in `MediaFileService._move_file` when source and destination are the same file, per design D7, and verify a test in `tests/test_filesystem.py` that simulates a case-insensitive destination, and that no-overwrite still refuses a different existing file
- [x] 3.3 Implement `check_rename` per design D4 and D6 (zones, prefix or capture date, allowed month, live folder collisions, expected-name error) and wire it into the `rename_media_file` tool with the reader kept by the lifespan, and verify `tests/test_server.py` cases for every scenario of "rename_media_file accepts only the normalized name in dated zones", "Rename check reads the capture date" and "rename_media_file refuses renames in the reserved zone"
- [x] 3.4 Verify that renames outside the dated library are unaffected: the existing `tests/test_filesystem.py`, `tests/test_index_coordinator.py` and `tests/test_server.py` rename tests pass unchanged, and add a test renaming `dokumenty/skan 01.PDF` to `dokumenty/skan_01.pdf`
- [x] 3.5 Document the naming rules for `rename_media_file` in README (rename section, the "Rename candidates" apply note, and the error a client sees), and mark the behavior change in the README introduction's tool list

## 4. Integration

- [x] 4.1 Update `.claude/skills/verify/drive.py` to apply a normalized name, attempt a refused rename (wrong date, reserved zone) and a format fix, then run the `media-mcp:verify` skill and confirm that the outputs differ from HEAD only as these specs describe
- [x] 4.2 Run the full test suite and `openspec validate enforce-normalized-media-names --strict`, and confirm both pass

## Workflow follow-up

- When archiving, update the Purpose of `openspec/specs/media-filename-normalization/spec.md`, which still says the capability renames nothing.
- After deployment, check `get_rename_candidates` on the `rodzinne` root and apply the first batch of proposals with `rename_media_file`.
