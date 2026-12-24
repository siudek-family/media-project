# Design

## Context

`DATE_TAGS` in `exiftool.py` lists what exiftool is asked for, and `_TAG_PRIORITY` in `normalization.py` orders the answers. A survey of the 589 `.AVI` and `.WAV` files without a normalized name found Nikon tags in 454, RIFF `DateTimeOriginal` in 8, the RIFF date and time pair in 35 and no date in 92.

## Goals / Non-Goals

**Goals:**
- Date those files from their own metadata.

**Non-Goals:**
- Using file system dates for the 92 files without any tag.
- Reading other RIFF or maker-note tags.

## Decisions

- The new tags come last, so no file that is dated today can change.
- The RIFF pair is read as its two tags and joined by the server. Asking exiftool for `Composite:DateTimeOriginal` was rejected: the composite is also built from other sources, such as IPTC dates of scanned images, which would widen the change.
- A date without a time gives no capture date, as for other day-only values.

## Risks / Trade-offs

- A camera clock that was wrong gives a wrong name or a misplaced entry → the month check reports the larger errors, and a proposal is applied only on request.
- Nikon `DateTimeOriginal` can also appear in images → EXIF `DateTimeOriginal` precedes it.
