# Proposal

## Why

A copy with a marker after the stem (`20240728_114232 1.heic`, `20240307_125603 (2).jpg`) sorts before its original in path order, because a space sorts before the dot. Proposals of a folder claim names in that order, so the copy took the plain name and the original got `-1`. Four such pairs in 2024 were proposed that way, against the rule that the original is named first and its copy gets the next free `-N`. Copies with `~2` were already right, since `~` sorts after the dot.

## What Changes

- Within each lookup batch, files whose stem ends with a copy marker (whitespace and digits, a number in parentheses, or `_N` or `~N` after a full time) are given their proposed names after the other files of the batch.
- The original now takes the plain name and the copy the next free `-N` suffix, whatever the path order.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: a marked copy is named after the other files, so it gets the `-N` suffix.

## Impact

- `media_server/normalization.py`: order of proposals in `build_lists`.
- `README.md`: one row in the rule table.
- Proposals can be listed in a different order within a batch of lookups.
