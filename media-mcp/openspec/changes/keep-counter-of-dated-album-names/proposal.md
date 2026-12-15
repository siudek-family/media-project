# Proposal

## Why

Album exports name photos with a counter, the days of the album and its title, such as `001_15-17.08.2014_Kazimierz.jpg`. The library holds at least 94 such photos in the event folder `2014/08/Wycieczka Kazimierz`, and their proposals repeat the date: `001_15-17.08.2014_Kazimierz.jpg` would become `20140815-133949.001_15-17.08.2014_Kazimierz.jpg`. The event folder already names the trip, so the user chose to keep only the counter: `20140815-133949.001.jpg`.

## What Changes

- A stem made of a counter, `_`, a day or a range of days in one month written `d[-d].M.yyyy` and optionally `_` and a title keeps only the counter when the capture day is in that range.
- Otherwise the stem is kept as written.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: a dated album name keeps only its counter.

## Impact

- `media_server/normalization.py`: `without_matching_date`.
- `README.md` and the `get_rename_candidates` description.
- Files already renamed with the long stem become format fixes.
