# Proposal

## Why

Three kinds of names in the library get proposals that repeat the date, held for a decision during the renaming of 2013 and 2014:

- The Lumia Camera app names photos taken in a mode `yyyyMMdd_HH_mm_ss_Selfie`, `_Pro` or `_Smart`. The time in the name is the time the photo was saved, from a second to about a minute and a half after the capture time, so `20141023_21_02_02_Selfie.jpg` would become `20141023-210152.21_02_02_Selfie.jpg`. The folder `2014/10` holds 28 such photos.
- Some exports write the day and time as `yyyyMMdd HH.mm.ss`, so `20131031 19.46.52.jpg` would become `20131031-194651.20131031_19.46.52.jpg`. Four photos in `2013/10` and `2013/11`.
- File managers add a copy marker such as ` 1` to a second copy. `20141026_006 1.jpg` would become `20141026-094654.006_1.jpg` next to `20141026-094654.006.jpg`, while the usual `-N` suffix already tells such copies apart. Two photos in `2014/10`.

The user chose to keep only the mode, to drop the spaced date, and to give a copy the original's name with the next `-N` suffix.

## What Changes

- A leading `yyyyMMdd_HH_mm_ss_` before `Selfie`, `Pro` or `Smart` is left out when its time is from one second before the capture time to two minutes after it.
- A leading `yyyyMMdd HH.mm.ss` (whitespace or `_` between the day and the time) is judged as `yyyyMMdd_HHmmss`.
- A trailing copy marker (whitespace and digits) is left out together with a leading date that is left out, unless nothing else would remain.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: camera mode names keep only the mode, a spaced day and time counts as the compact form, and a copy marker goes with the date.

## Impact

- `media_server/normalization.py`: `without_matching_date` and `normalized_name`.
- `README.md` and the `get_rename_candidates` description.
- Files already renamed with the long stem become format fixes.
