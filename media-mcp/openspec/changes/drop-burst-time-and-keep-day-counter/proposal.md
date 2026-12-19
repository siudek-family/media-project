# Proposal

## Why

Two kinds of names in the library keep a date that only repeats the capture time, so their proposed names hold the date twice:

- Google Camera names burst and portrait photos `00000IMG_00000_BURST20190801190721924_COVER.jpg` and `00000PORTRAIT_00000_BURST20190801190731812.jpg`, with the burst's day, time and milliseconds after `BURST`. 21 photos in `2019/07/2019 07-08 Cypr Wakacje/` and `2020/04` would become names such as `20190801-190731.00000PORTRAIT_00000_BURST20190801190731812.jpg`.
- Photos numbered after their day, `20200216-1.JPEG` and `20200531-001.jpg`, keep the whole stem, because digits after a day and `-` are read as the end of a range of days. Six photos in 2020/02 and 2020/05 would become names such as `20200531-162016.20200531-001.jpg`.

The user chose to apply both rules, as the safe ones among the held files.

## What Changes

- A `BURSTyyyyMMddHHmmssfff` anywhere in a stem keeps only `BURST` when its day and time are within the window of a leading full time, ten seconds before the capture time to three seconds after it.
- A matching leading day followed by `-` and a counter that ends the stem keeps only the counter, when the counter has three digits or is a number no greater than the day of the month, which cannot be the last day of a range in that month.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: the burst time is left out when it matches, and a counter after a day and a hyphen is kept alone.

## Impact

- `media_server/normalization.py`, `README.md` and the `get_rename_candidates` description.
- The prefixes (`00000`, `00100d`) and `_COVER` stay, so the photos of one burst taken in the same second keep different names.
- The milliseconds of the burst leave the name.
- A range of days written with only its last day (`20061020-21`) and a counter with more text after it (`20061020-5_Wycieczka`) are kept as before. So is `2021/05/20210523-1.jpg`, captured on 2021-05-22.
