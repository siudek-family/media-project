# Design

## Context

The server asks exiftool for a fixed list of date tags (`DATE_TAGS` in `media_server/exiftool.py`, with `-G1`, so keys come back as `Group:Tag`) and picks the first usable one in the order of `_TAG_PRIORITY` in `media_server/normalization.py`. Each entry says whether the value is UTC: only QuickTime `CreateDate` and `MediaCreateDate` are; every other value is used as written, offset ignored. The motivation is in proposal.md, and the required order and scenarios are in the spec delta.

A check on the library showed the shape of the data: the 14 converted videos carry UserData `DateTimeOriginal` with an offset (`+03:00` on Cyprus, `+02:00` in Poland), while the 44 unconverted videos in the same folders have no such tag. exiftool 13.50 writes and reads this tag in the `date` atom of the `udta` box and reports it as `UserData:DateTimeOriginal`.

## Goals / Non-Goals

**Goals:**

- The 14 converted videos get their recorded time without any manual metadata edit.
- An XMP `DateCreated` added by hand still overrides every video date.

**Non-Goals:**

- Other UserData date tags, such as `©day`, which exiftool reports under a different name.
- Comparing two dates in one file to detect a conversion; the first usable tag still wins.
- Finding or removing the converted copies that duplicate original videos.

## Decisions

### D1: Place UserData `DateTimeOriginal` after XMP `DateCreated` and before QuickTime `CreateDate`

XMP `DateCreated` is the documented way to correct a wrong video date, so it must stay ahead of anything a file brings with it. UserData `DateTimeOriginal` must come before QuickTime `CreateDate`, because that is the tag the converter overwrote.

Alternative: put it with the primary tags before XMP. Rejected, because a wrong UserData date could then no longer be corrected without changing existing tags.

### D2: Use the value as written

The value is read like Keys `CreationDate` and XMP `DateCreated`: the date and time before the offset is the local wall-clock time at the recording place, and the offset is ignored. A video recorded on Cyprus at `17:51:36+03:00` is named `…-175136`, the same way an iPhone video with Keys `CreationDate` from the same trip is named.

Alternative: convert it through the offset to the configured time zone. Rejected, because it would name the converted copy one hour earlier than its original and break the rule that only UTC QuickTime dates are converted.

### D3: Request the tag as `-UserData:DateTimeOriginal` and match the key exactly

The request names the group, so exiftool returns only this tag and not the EXIF or H.264 tags of the same name, which already have their own entries. `quicktime_local_time` does not apply to it, because it applies only to the UTC QuickTime dates.

## Risks / Trade-offs

- [A converter could copy a wrong date into UserData] → An added XMP `DateCreated` still wins (D1).
- [The tag adds a little to every exiftool call] → It is one more tag in an existing request; no extra process or call.

## Migration Plan

1. Merge and rebuild the `media-mcp` container.
2. On the next pass, the 14 videos leave the misplaced list and appear as rename candidates with their recorded times.
3. Rollback: revert the commit and rebuild. No stored state or file metadata is changed.
