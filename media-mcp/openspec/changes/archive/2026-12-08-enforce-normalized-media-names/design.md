# Design

## Context

See proposal.md for motivation and `specs/media-filename-normalization/spec.md` for the required behavior. Today `normalization.py` holds pure functions: path selection (`_CANDIDATE_PATH`, `_NORMALIZED_NAME`), tag priority, `_name_parts` and `proposed_name`, and the bounded walk `build_lists`. `rename_candidates.py` holds `CaptureDateReader`, which owns the exiftool client and an in-memory cache keyed by `(root_id, relative_path)` and validated against the index record's size and mtime, and `CandidateWorker`, which recomputes the lists after debounced index changes. `rename_media_file` in `server.py` calls `MediaFileService.rename_media_file` and then `IndexCoordinator.acknowledge_mutation`. `MediaFileService._move_file` renames by hard link plus unlink after checking `destination.exists()`. Libraries live on WSL drvfs mounts of Windows drives, which ignore case.

## Goals / Non-Goals

**Goals:**
- One pure definition of zones, allowed months and normalized names, used by the lists and by the rename check, so the two cannot disagree.
- Keep `MediaFileService` a plain filesystem layer; the naming policy sits in front of it at the tool boundary.
- Make the rename check cost no exiftool read in the normal flow (list, then apply).

**Non-Goals:**
- Reading metadata of prefixed files, for the format-fix group or for the rename check.
- Changing `move_media_file` or the index coordinator's mutation acknowledgement.
- Bulk or batch rename tools; a group is applied with one `rename_media_file` call per file.

## Decisions

### D1. Zones and normalization as pure functions in `normalization.py`

`zone(relative_path)` classifies a path as month, event, reserved or free from one regular expression over the root-relative path, `^(\d{4})/(0[1-9]|1[0-2])/(?:([^/]+)/)?([^/]+)$` for the dated zones. The reserved zone uses `^\d{4}/[^/]+$` for files directly in a year folder and `^\d{4}/(0[1-9]|1[0-2])/[^/]+/[^/]+/.+$` for anything deeper than an event folder. Other paths under a four-digit folder, such as `2003/13/a.jpg`, have no rule, as the spec requires. `allowed_months(zone)` returns one month, or two with the December-to-January rollover. `normalized_name(name, date, taken)` replaces `_name_parts` and `proposed_name`: it splits off the final extension with `PurePosixPath.suffix`, normalizes the stem (D2, D3), lower-cases the extension and picks the lowest free `-N` against `taken`, a set of case-folded names. `prefix_date(name)` parses `yyyyMMdd-HHmmss[-N].` into a datetime, or returns None for a non-date prefix such as `20031399-…`. A prefix followed only by a word without a dot, such as `20200501-120000.JPG` or `20200512-230000.README`, has no normalized form: the word cannot be told apart from an extension, so such names are neither listed nor renamed.

`Candidate` gains the folder string and the zone, so `folder` is no longer derived from year and month alone, since event folders have a deeper parent.

*Alternative:* a separate policy module. Rejected: the list code already lives in `normalization.py`, and splitting the rules across modules is exactly the drift this change removes.

### D2. Stem normalization order

The order is mojibake repair, NFC, `strip()`, then `re.sub(r"\s+", "_", stem)`. Python's `\s` and `str.strip()` cover the no-break space U+00A0 and other Unicode whitespace. Repair comes first because a garbled stem can contain `Â` followed by U+00A0, the cp1252 decoding of UTF-8 `C2 A0`, which whitespace collapsing would otherwise destroy.

### D3. Mojibake repair

The stem is mapped back to bytes with a custom table: the Windows-1252 encoding for its 251 defined bytes, and U+0081, U+008D, U+008F, U+0090 and U+009D mapped to their own byte values. The table is built once from `bytes(range(256)).decode("cp1252", errors=...)`. If any character is not in the table, the stem is kept. Otherwise the bytes are decoded as strict UTF-8, and the result is used only if decoding succeeds and differs from the input. Pure ASCII round-trips to itself and is untouched. Correct Polish text contains characters outside Windows-1252 (`ż`, `ł`, `ą`), so it fails the mapping and is kept.

*Alternative:* the `ftfy` library. Rejected: it adds a dependency and uses heuristics across many encodings, while the spec asks for one exact, reversible repair.

### D4. Policy at the tool boundary

`server.rename_media_file` applies `check_rename(root_id, source, destination)` before calling `_mutate_media_file`:

1. Classify the source zone. Free means proceed unchanged. Reserved means refuse.
2. If `prefix_date(source_name)` is set, the date comes from the name. Otherwise it comes from the capture date (D5).
3. Check that the month is allowed (D1).
4. Compute the expected name with `taken` taken from the live folder (D6).
5. Refuse if `expected == source_name` or `destination_name != expected`, naming the expected name in the error.

The refusal is a `MediaAccessError` subclass, so clients see it like any other validation error. `MediaFileService.rename_media_file` and its tests stay unchanged, and the coordinator tests that rename root-level files keep working.

*Alternative:* enforcing in `MediaFileService`. Rejected: the service has no exiftool or time zone and is reused by `move_media_file`. Putting the policy there would also drag metadata reads into unit tests of plain file operations.

### D5. Single-file capture date lookup

`CaptureDateReader` gains `capture_date_of(root_id, relative_path)`, used by the rename check. Instead of an index record, it takes size and mtime from a live `get_file_info`, so a file the index has not yet observed works too. It shares the same cache dictionary and lock and the same exiftool client, which serializes requests with its own lock. A cache hit with matching size and mtime returns without exiftool. A miss reads one file and stores the result, so the worker's next recomputation also benefits. `ExiftoolUnavailable` and `ExiftoolFailed` become refusals. The server keeps a reference to the reader beside `rename_candidates`. Outside the lifespan, for example in unit tests of the tool without a running server, the reader is None and a rename that needs a date is refused as unavailable.

The live record and the index record must format `modified_at` identically. Both come from `MediaFileService._metadata`, and a test pins this.

### D6. Collision names for the rename check come from the live folder

The rename check lists the source's folder with `os.scandir`. That's one directory read, without stat calls, since `DirEntry.name` is enough. It case-folds the names and removes the source's own name before choosing the suffix. The lists use index names (`_folder_names`), built once per folder and run. Format fixes are computed first, and each proposed name, from a format fix or a rename proposal, is added to that folder's set, so no two entries of one run propose the same name. A proposal with a `-N` suffix assumes that the proposals before it are applied first. The rename check therefore also accepts the normalized name with any other `-N` suffix that is free in the live folder, so proposals of one folder can be applied in any order. A wrong date, stem or extension is still refused. Using the live folder at rename time matters because the client may have renamed other files of the folder seconds earlier and the index may lag. `_move_file`'s no-overwrite check still covers the remaining race.

### D7. Case-only renames on case-insensitive filesystems

A format fix such as `…HPIM0225.JPG` to `…HPIM0225.jpg` fails today on drvfs, because `destination.exists()` is true for the same file and `os.link` reports `EEXIST`. `MediaFileService._move_file` therefore treats a rename as case-only when both names are in the same folder, differ only in case, and `os.path.samefile` holds. Such a rename skips the no-overwrite check and uses `os.rename`. Linux may treat a rename between two names of one file as a no-op, and this could not be tested on a real drvfs mount, so the result is checked with one `os.listdir`:

- If only the new name is listed, the rename is done.
- If both names are listed, they are hard links on a case-sensitive filesystem, so the old name is unlinked.
- If only the old name is listed, the file is renamed through a temporary name in the same folder, which is restored if the second step fails.

The index acknowledgement already handles `source != destination` paths. Index keys are case-sensitive strings, so the old key is removed and the new one added.

*Alternative:* always using a temporary name. Rejected as the first choice: it leaves a window with a foreign name on disk and doubles the notifications. It stays as the fallback.

### D8. Building the three groups

`build_lists` keeps its single path-ordered walk and early stop for the two metadata-dependent lists. A prefixed path in a dated zone needs no lookup: if its prefix month is not allowed, it goes to the misplaced list with `source_tag` `"filename"`; otherwise it is skipped by the walk. A separate pass over all snapshot paths, with no I/O, computes format fixes: prefixed, in a dated zone, prefix month allowed, and the name differs from `normalized_name(name, prefix_date, taken)`. That pass keeps the first 10 and counts all. It runs before the walk and is published immediately, so format fixes are available even while the first metadata walk is still running.

If exiftool is unavailable, the result keeps state `unavailable` and its error, but it still carries the format-fix group, since that group never needed metadata.

### D9. Response shape

```
{
  ...existing fields...,
  "rename_candidates": [{"relative_path", "proposed_name", "capture_time", "source_tag"}],
  "misplaced": [{"relative_path", "capture_time", "source_tag",
                 "expected_folder"            // month zone
                 | "allowed_months": ["2003/08", "2003/09"]}],   // event zone
  "misplaced_truncated": false,
  "format_fixes": [{"relative_path", "proposed_name"}],
  "format_fixes_truncated": true,
  "format_fixes_total": 37
}
```

`expected_folder` stays on month-zone entries, so existing clients that read it keep working there.

## Risks / Trade-offs

- [Behavior change for existing clients: renames in `yyyy/` trees that used to succeed now fail] → The error says which name is expected, or that the reserved zone has no rule yet. Renames outside `yyyy/` are unchanged.
- [Same-month wrong camera dates still produce confident names] → Unchanged from the previous change. Mismatches between prefix and capture dates are left for the planned library-wide audit.
- [The prefix of a file renamed by another tool may be wrong, and format fixes keep it] → This is by design: a format fix changes formatting only. The future audit addresses dates.
- [The mojibake repair could change a legitimate name made only of characters inside Windows-1252 that happens to form valid UTF-8] → This needs a sequence like `Ã` followed by a byte in 0x80–0xBF, which is very unlikely in real names. The repaired name is visible in the list before anyone applies it.
- [A rename check after a server restart reads metadata once per file] → It's one read per renamed file, and the worker's recomputation warms the cache anyway.
- [`os.rename` for case-only changes behaves differently on case-sensitive filesystems] → The branch is taken only when `samefile` is true and the names differ by case. On a case-sensitive filesystem these are two different files, so `samefile` is false and no-overwrite still applies.

## Migration Plan

No configuration change. Deploy by rebuilding the `media-mcp` image. To roll back, use the previous image, which restores unrestricted renames. Nothing is persisted. After deployment, the existing verify drive script must apply the normalized name for its dated rename.
