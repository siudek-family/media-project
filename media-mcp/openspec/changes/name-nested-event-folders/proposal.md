# Proposal

## Why

Only files directly in a `yyyy/MM` folder or one folder below it get a normalized name. The library holds 10,224 media files nested deeper, in the folders of weddings and trips (for example `2023/08/<event>/<photographer>/` or `2008/09/<trip>/<source>/<day>/`). About 6,800 of them have no date prefix and a capture date that fits their folder, and the user wants them named like the rest of the library.

## What Changes

- Every folder below a root-level `yyyy/MM` folder, at any depth, is an event folder: its files are rename candidates, format fixes and misplaced files under the rules that already hold one level below, including the two allowed months, the `yyyy/MM` of the folder path.
- `rename_media_file` accepts the normalized name there instead of refusing every rename.
- Only files directly in a root-level `yyyy` folder stay in the reserved zone.
- No folder is left out, photographers' deliveries included.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: the event zone covers every depth below `yyyy/MM`, and the reserved zone shrinks to files directly in a year folder.

## Impact

- `media_server/normalization.py`: the dated and reserved path patterns and the refusal message.
- `README.md` and the `rename_media_file` and `get_rename_candidates` descriptions.
- The misplaced list gains the deeper files whose date is outside their months (about 340, mostly from a camera set to the wrong year). They are not changed.
- The first computation after a restart reads the dates of about 9,000 more files, which takes several minutes more.
- Moves are unchanged: they already keep the whole path below `yyyy/MM`.
