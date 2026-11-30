# Design

## Context

See proposal.md for motivation. Today root handling lives in:

- `config.py` `parse_media_configuration`: `media_roots` must be a non-empty JSON object with non-empty string ids and string paths.
- `filesystem.py` `MediaFileService`: stores the dict; `_get_root` raises "No media roots are configured..." when empty, "Unknown media root" for unknown ids, and checks absolute path, link components, existence and directory; `configured_roots`, `index_root_bindings`, `validate_configuration` and `_get_catalog_root` iterate the dict.
- `config.py` `validate_index_location`: iterates `config.media_roots.values()` for overlap with the index state directory.

Module dependencies must stay acyclic (see the earlier fix that removed circular imports between `media_server` modules).

## Goals / Non-Goals

**Goals:**
- One type owns the root set and every rule about an individual root.
- `MediaFileService` depends on that type, not on a raw dict.
- Identical observable behaviour and error messages.

**Non-Goals:**
- New rules (root count, allowed ids, root-vs-root overlap, top-level layout).
- Moving the catalog-vs-roots or index-vs-roots separation checks into the new type; those are relations between the roots and other configured locations.

## Decisions

**New module `media_server/media_roots.py` with a frozen `MediaRoots` class.**
It imports only `media_server.errors` and `media_server.paths`, so both `config.py` and `filesystem.py` can import it without cycles.
Alternative: put the class in `config.py`. Rejected: `filesystem.py` would then import `config.py`, which already imports `filesystem.py`.

**API:**
- `MediaRoots(roots: Mapping[str, Path])`: stores an immutable copy; performs no validation, so an empty set can still be constructed and fails at use time as today.
- `MediaRoots.parse(raw: object) -> MediaRoots`: the JSON-shape checks moved from `parse_media_configuration`, with the same messages ("'media_roots' must be a JSON object.", "No media roots are configured.", "Each media root must have a non-empty string identifier and a string path.").
- `ids() -> list[str]`: sorted identifiers.
- `paths() -> list[Path]`: configured (unresolved) paths, for `validate_index_location`.
- `resolve(root_id) -> Path`: body of today's `_get_root`, same messages.
- `validate() -> None`: resolves every root.
- `bindings() -> dict[str, Path]`: validated `root_id -> resolved path`, replacing the body of `index_root_bindings`.

`MediaFileService` keeps its public methods (`configured_roots`, `index_root_bindings`, `validate_configuration`) as thin delegations so `server.py`, `index_coordinator.py` and the index code are untouched. Internal `_get_root` calls become `self._roots.resolve(...)`.

**Not a `Mapping` subclass.** An explicit, small API makes it obvious where root rules live and stops callers from reaching for raw, unvalidated paths. Alternative: subclass `collections.abc.Mapping` so `config.media_roots == {...}` keeps working in tests. Rejected: it reintroduces the dict-shaped surface the refactor removes; the few test assertions are updated instead.

**No dict accepted by `MediaFileService`.** Callers always pass `MediaRoots`; tests wrap their dicts with `MediaRoots({...})`. A single input type keeps the boundary clear.

## Risks / Trade-offs

- [Error-message drift breaks tests or user expectations] -> Move the message strings verbatim; existing `tests/test_config.py` and `tests/test_filesystem.py` assertions act as the regression check.
- [Hidden import cycle] -> `media_roots.py` imports only `errors` and `paths`; verify with the full test run and `python -c "import media_server.server"`.
- [Internal signature change for `MediaFileService`] -> Only in-repo callers exist; all are updated in this change.
