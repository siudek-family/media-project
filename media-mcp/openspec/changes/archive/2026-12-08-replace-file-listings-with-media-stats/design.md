# Design

## Context

See proposal.md for motivation. Each root's `IndexView` holds a `RootView` with a `records` dict and a sorted `keys` list. The index worker (`IndexCoordinator`) is the only writer: discovery, reconciliation, notifications and rename/move acknowledgements all go through `IndexView.publish(root_id, records, removed)`. MCP tools read under a short lock. `get_media_index_status` already exposes freshness fields, and `list_indexed_media_files` returns those fields plus a page of records through `IndexView.page`.

The listing tools are also used outside production code: the end-to-end tests in `tests/test_index_integration.py` and the verify skill driver (`.claude/skills/verify/drive.py`) observe index contents through `list_indexed_media_files`, and coordinator tests read records through `IndexView.page`.

## Goals / Non-Goals

**Goals:**

- Serve statistics in time independent of the number of indexed files, so a 500k-file root answers as fast as a small one and the worker is not blocked by long reads under the lock.
- Keep the media-kind table in one place so later "find files needing attention" tools (for example audio/video needing transcription) can reuse it.

**Non-Goals:**

- Statistics across all roots in one call, per-directory breakdowns, date histograms or size distributions.
- Configurable kind tables, content sniffing or EXIF-based classification.
- Any change to index eligibility, reconciliation, notifications or mutation coordination.

## Decisions

### Fixed extension-to-kind table in code

A module-level mapping in a new `media_server/media_kinds.py` maps lowercased extensions to `image`, `video` or `audio`; everything else is `other`. The extension is `PurePosixPath(filename).suffix.lower()`, so `.DS_Store` and `README` have the empty extension and `archive.tar.gz` has `.gz`. The initial table:

- image: `.jpg .jpeg .png .gif .bmp .tif .tiff .webp .heic .heif .avif .dng .cr2 .cr3 .nef .arw .orf .rw2 .raf .srw .pef`
- video: `.mp4 .m4v .mov .avi .mkv .wmv .mpg .mpeg .mts .m2ts .3gp .webm .flv .vob`
- audio: `.mp3 .m4a .aac .wav .flac .ogg .opus .wma .aiff .aif .amr`

Alternatives: a configurable table would collide with the rule that the `index` config object accepts only `reconcile_interval_seconds` and adds validation for a need nobody has yet; content sniffing would read file contents, which the index forbids. The per-extension breakdown keeps unrecognised formats visible, so a missing extension shows up in `other` and can be added in a later release.

### Incremental per-extension aggregates maintained in `publish`

`RootView` gains `extensions: dict[str, ExtensionTotals]` (file count and bytes per lowercased extension). `publish` already knows the old and the new record for each changed path, so it subtracts the old record's contribution and adds the new one; an entry whose count reaches zero is deleted. The revision rules are unchanged.

At read time `IndexView.stats(root_id)` copies the extension map under the lock (its size is the number of distinct extensions, not files), then outside the lock derives totals, per-kind sums, media totals, the sorted top-50 list and the remainder.

Alternative: computing everything by iterating `records` on each call. It is simpler, but it is O(files) under the lock, roughly 100 ms or more for 500k records on every call, during which the worker cannot publish. The incremental update adds O(1) work per changed record.

### Response shape

`get_media_stats(root_id)` returns the existing status fields (`root_id`, `record_count`, `revision`, `state`, `verified`, `live_notifications`, `last_successful_reconciliation_at`, `errors`) merged with:

```json
{
  "total": {"files": 4, "bytes": 135},
  "media": {"files": 3, "bytes": 130},
  "by_kind": {
    "image": {"files": 2, "bytes": 30},
    "video": {"files": 1, "bytes": 100},
    "audio": {"files": 0, "bytes": 0},
    "other": {"files": 1, "bytes": 5}
  },
  "by_extension": [
    {"extension": ".jpg", "kind": "image", "files": 2, "bytes": 30},
    {"extension": ".json", "kind": "other", "files": 1, "bytes": 5},
    {"extension": ".mp4", "kind": "video", "files": 1, "bytes": 100}
  ],
  "other_extensions": {"extensions": 0, "files": 0, "bytes": 0}
}
```

The status fields are included rather than requiring a second call, matching how `list_indexed_media_files` already embedded them, so one response tells the client whether the numbers are complete. `get_media_index_status` stays as the cheap freshness probe. The extension cap (50) is a module constant.

### Removing listing code and keeping tests observable

`MediaFileService.list_media_files`, `IndexView.page` and both MCP tools are deleted. For tests:

- In-process coordinator and index tests use `IndexView.paths(root_id)` (already exists) and a small new `IndexView.record(root_id, path) -> FileMetadata | None` accessor for size and mtime assertions. These are internal methods and are not exposed as tools.
- End-to-end MCP tests in `tests/test_index_integration.py` assert through `get_media_stats` (counts, bytes, per-extension entries, revision) and `get_file_info` for specific known paths. They check the same lifecycle behavior (discovery, notifications, rename) by observing aggregate changes instead of path lists.
- The verify skill driver switches its listing calls to `get_media_stats` and keeps its error-path checks (unknown root, unsafe root) on the remaining tools.

## Risks / Trade-offs

- [Aggregates drift from `records` if a future write path bypasses `publish`] → `publish` stays the only mutator of `RootView.records`. A unit test checks that `stats` equals a from-scratch recomputation over `records` after a randomized sequence of publishes and removals.
- [Clients that call the removed tools break] → The tools are removed outright, with no deprecation period: the only known clients are local agents in this workspace. The README and the REMOVED requirement name the replacements.
- [Integration tests lose path-level observability over MCP] → Rename/move coverage is kept through extension-changing renames (which shift per-extension counts) and `get_file_info` on the destination. Path-exact assertions stay in in-process coordinator tests.
- [Extension table is incomplete for some cameras or formats] → Unknown formats land in `other` and appear in `by_extension`, so gaps are visible. Extending the table changes only the classification of statistics.
