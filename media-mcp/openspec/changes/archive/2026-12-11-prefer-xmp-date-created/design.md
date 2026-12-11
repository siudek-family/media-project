# Design

## Context

`capture_date` in `media_server/normalization.py` walks `_TAG_PRIORITY` and returns the first value that parses. exiftool already reads XMP `DateCreated` for every candidate, so the data is available; only its rank is too low. See proposal.md for the motivation.

### What led to this change (2026-12-11)

While cleaning up the library, the misplaced list kept returning videos whose embedded date was wrong. Two causes were found:

1. **Converted videos.** Videos named after days in August 2019 to January 2020 had QuickTime `CreateDate` values from two days in October and November 2020. The conclusion that a conversion replaced the date is inferred from the names; it was not confirmed.
2. **A camera that writes local time.** A motion-triggered camera names its files after the local start time and stores the local *end* time in `CreateDate`, where the specification expects UTC. For example, `20220731 221728 ….MP4` with a duration of 30 s had `CreateDate` `2022:07:31 22:17:58`. The server added two hours, which moved the video to August. All 25 such videos found in the 2022 folders matched "time in the name + duration = `CreateDate`" to within about a second, and the owner confirmed for the example that the name is in Polish time. Only one of them was listed as misplaced, because only there the two hours crossed a month boundary; the others would silently have got names one or two hours late.

`quicktime_local_time` exists for cameras of the second kind, but it matches by make and model and these files report neither. The remaining tags (`h264`, `VideoHandler`) are too generic to identify a camera.

The owner's constraints: the correction has to live in the file, existing metadata must not be modified, and the tag should be an industry standard rather than a vendor's.

On the same day a read-only scan of the whole library found no MP4, MOV or M4V file with XMP `DateCreated`, so the new order changes no existing video's date.

## Goals / Non-Goals

**Goals:**

- Let an added XMP date win over a wrong QuickTime date without touching the existing tags.

**Non-Goals:**

- Writing metadata from the server.
- Detecting cameras that store local time from the file name and duration.
- Accepting an XMP date without a time. It stays skipped, because a normalized name needs hours, minutes and seconds.

## Decisions

### D1: XMP ranks right after EXIF `CreateDate`

QuickTime and H.264 dates are written by devices and converters, while an XMP date in a video is normally added on purpose. EXIF and Keys dates stay first, so photos that have an EXIF date and iPhone videos keep their dates.

Ranking XMP first of all was rejected, because editing software could then change the dates of photos.

Other ways to correct the date that were considered:

| Option | Why not |
| --- | --- |
| Overwrite QuickTime `CreateDate` | Destroys the original value. It is the only option that Windows Explorer is likely to show. |
| Keys `CreationDate` (`com.apple.quicktime.creationdate`) | Works without a server change and is read by more video programs, but it is an Apple key; the owner chose XMP alone, knowing this. |
| Both XMP and Keys `CreationDate` | Same objection; the owner decided against it. |
| A custom XMP namespace | Unreadable for other programs and needs an exiftool configuration file. |
| An XMP sidecar file | The server would have to move and rename two files together. |
| Detect local time from the name and duration | Covers only the second cause, only names with a time, and misreads iOS exports whose names are in UTC. |
| Extend `quicktime_local_time` | The files report no make or model. |

`photoshop:DateCreated` was chosen because XMP is ISO 16684-1 ([Adobe](https://developer.adobe.com/xmp/docs/xmp-specifications/)), the IPTC Video Metadata Hub maps its "Date Created" property to it ([IPTC](https://iptc.org/std/videometadatahub/recommendation/1.7)), and its value is ISO 8601 with an optional time zone ([Adobe](https://developer.adobe.com/xmp/docs/xmp-namespaces/xmp-data-types/)). Known limit: programs do not read it from videos consistently; for example, the date tags listed for [Immich 1.137.3](https://github.com/immich-app/immich/issues/20552) do not include it.

### D2: Every XMP namespace with `DateCreated` keeps matching

The pattern `XMP-[\w-]+:DateCreated` stays as it is. Only its position changes, so the rule stays a single reordered entry.

### D3: The offset is not converted

Values with an explicit offset are used as written, like Keys `CreationDate`. `2022-07-31T22:17:28+02:00` means 22:17:28 on the clock where the video was recorded.

## Risks / Trade-offs

- [Videos that already have a wrong XMP `DateCreated`, such as an export date written by editing software, change their capture date] → Before deployment, list the videos that have the tag with a read-only exiftool command and review them. Nothing is renamed without a request from the client.
- [A converter may drop the XMP packet] → The date in the normalized file name remains.

## Migration Plan

Rebuild and restart the `media-mcp` container. Capture dates are cached in memory only, so a restart reads them again. To roll back, deploy the previous image; the added tags do no harm.
