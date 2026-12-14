# media-filename-normalization Specification

## Purpose

Identify media files in dated `yyyy/MM` folders that lack a normalized date-based filename, propose that name from embedded capture metadata, flag files whose capture date contradicts their folder, and hold `rename_media_file` to the normalized name there. Nothing is renamed until a client asks for it.

## Requirements

### Requirement: Rename candidates are selected by path

A file SHALL be a rename candidate only if it is in a dated zone (directly in a root-level `yyyy/MM` folder, with a four-digit year and a month from `01` to `12`, or directly in one event folder below it) and its name does not start with the date prefix `yyyyMMdd-HHmmss.` or `yyyyMMdd-HHmmss-N.`. Selection SHALL use indexed paths only and SHALL consider only files the index holds.

#### Scenario: Camera file in a month folder is a candidate
- **WHEN** the index holds `2020/05/IMG_1234.JPG`
- **THEN** that file is a rename candidate

#### Scenario: Camera file in an event folder is a candidate
- **WHEN** the index holds `2020/05/event/IMG_4.jpg`
- **THEN** that file is a rename candidate

#### Scenario: Already normalized names are not candidates
- **WHEN** the index holds `2020/05/20200512-143015.IMG_1234.jpg` or `2020/05/20200512-143015-1.IMG 1234.JPG`
- **THEN** neither file is a rename candidate

#### Scenario: Files outside a root-level month folder are not candidates
- **WHEN** the index holds `Wakacje/2020/05/IMG_1.jpg`, `2020/IMG_2.jpg`, `2020/13/IMG_3.jpg` or `2020/05/event/day1/IMG_5.jpg`
- **THEN** none of those files is a rename candidate

#### Scenario: Name with another date format is still a candidate
- **WHEN** the index holds `2020/05/IMG_20200512_143015.jpg`
- **THEN** that file is a rename candidate, and its original stem is kept unchanged in the proposal

### Requirement: Capture date comes from embedded metadata with ordered fallbacks

The capture date SHALL be taken from the first usable tag in this order: EXIF `DateTimeOriginal`, QuickTime Keys `CreationDate`, EXIF `CreateDate`, XMP `DateCreated`, QuickTime UserData `DateTimeOriginal`, then as fallbacks QuickTime `CreateDate`, QuickTime `MediaCreateDate`, H.264 `DateTimeOriginal` and PNG `CreationTime`. Filesystem dates SHALL NOT be used. A file without a usable tag SHALL appear in neither list.

#### Scenario: Primary tag wins over fallbacks
- **WHEN** a candidate has both EXIF `DateTimeOriginal` and XMP `DateCreated` with different values
- **THEN** the capture date is taken from EXIF `DateTimeOriginal`

#### Scenario: XMP date corrects a wrong video date
- **WHEN** `2022/07/clip.MP4` has QuickTime `CreateDate` `2022:07:31 22:17:58` and XMP `DateCreated` `2022-07-31T22:17:28+02:00`, and the configured time zone is `Europe/Warsaw`
- **THEN** the capture time is 2022-07-31 22:17:28, and the file is proposed as `20220731-221728.clip.mp4` instead of being reported as misplaced

#### Scenario: XMP date without a time is skipped
- **WHEN** a video has XMP `DateCreated` `2019-08-10` and a valid QuickTime `CreateDate`
- **THEN** the capture date is taken from QuickTime `CreateDate`

#### Scenario: UserData date corrects a converted video
- **WHEN** `2019/08/IMG_0927.MP4` has QuickTime `CreateDate` `2020:11:09 11:00:28` and UserData `DateTimeOriginal` `2019:08:10 17:51:36+03:00`, and the configured time zone is `Europe/Warsaw`
- **THEN** the capture time is 2019-08-10 17:51:36, as written, and the file is proposed as `20190810-175136.IMG_0927.mp4` instead of being reported as misplaced

#### Scenario: Added XMP date precedes the UserData date
- **WHEN** a video has XMP `DateCreated` `2019-11-10T09:43:11+01:00` and UserData `DateTimeOriginal` `2019:11:10 09:40:00+01:00`
- **THEN** the capture date is taken from XMP `DateCreated`

#### Scenario: UserData date without a time is skipped
- **WHEN** a video has UserData `DateTimeOriginal` `2019:08:10` and a valid QuickTime `CreateDate`
- **THEN** the capture date is taken from QuickTime `CreateDate`

#### Scenario: Fallback used when primary tags are absent
- **WHEN** a candidate video has no EXIF, Keys, XMP or UserData date tags but has QuickTime `MediaCreateDate`
- **THEN** the capture date is derived from QuickTime `MediaCreateDate`

#### Scenario: Zero or malformed dates are ignored
- **WHEN** a tag holds `0000:00:00 00:00:00` or a value that is not a valid date and time
- **THEN** that tag is skipped and the next tag in order is tried

#### Scenario: No usable date
- **WHEN** a candidate has no usable date tag, for example an image whose metadata a messaging app stripped
- **THEN** the file appears in neither the rename-candidate list nor the misplaced list

### Requirement: Capture time is expressed in local time

The capture date and time SHALL be local wall-clock time. Values without an offset or with an explicit offset SHALL be used as written. QuickTime `CreateDate` and `MediaCreateDate`, which are stored in UTC, SHALL be converted to the configured time zone, except for files from a camera listed in `quicktime_local_time`, whose QuickTime `CreateDate` and `MediaCreateDate` SHALL be used as written.

#### Scenario: Tag with an explicit offset
- **WHEN** Keys `CreationDate` is `2020:05:12 14:30:15+02:00`
- **THEN** the capture time is 2020-05-12 14:30:15

#### Scenario: UTC video time is converted
- **WHEN** the configured time zone is `Europe/Warsaw` and the capture date comes from QuickTime `CreateDate` `2020:05:12 12:30:15`
- **THEN** the capture time is 2020-05-12 14:30:15

#### Scenario: Conversion crosses a month boundary
- **WHEN** a QuickTime UTC time of `2020:05:31 23:30:00` is converted to `Europe/Warsaw`
- **THEN** the capture month is June 2020

#### Scenario: Listed camera keeps its local video time
- **WHEN** `quicktime_local_time` lists make `NIKON DIGITAL CAMERA` and model `S3`, and a video with that make and model has only QuickTime `CreateDate` `2006:12:31 23:52:57`
- **THEN** the capture time is 2006-12-31 23:52:57 and the file is not misplaced in `2006/12`

#### Scenario: Listed camera, MediaCreateDate fallback
- **WHEN** a video from a listed camera has no QuickTime `CreateDate` but has QuickTime `MediaCreateDate` `2006:12:31 23:52:57`
- **THEN** the capture time is 2006-12-31 23:52:57

#### Scenario: Camera matching ignores case and surrounding spaces
- **WHEN** `quicktime_local_time` lists make `Nikon Digital Camera` and model `S3`, and the file reports make `NIKON DIGITAL CAMERA ` and model `s3`
- **THEN** the file's QuickTime dates are used as written

#### Scenario: Unlisted camera is still converted
- **WHEN** `quicktime_local_time` lists only make `NIKON DIGITAL CAMERA` and model `S3`, and a video reports make `NIKON DIGITAL CAMERA` and model `S10`, or reports no make or model
- **THEN** its QuickTime `CreateDate` is converted from UTC to the configured time zone

#### Scenario: Other tags are unaffected
- **WHEN** a file from a listed camera has Keys `CreationDate` or EXIF `DateTimeOriginal`
- **THEN** that tag is chosen and interpreted exactly as for any other camera

### Requirement: Proposed name format

The proposed name of a rename candidate whose capture month is allowed for its folder SHALL be its normalized file name. A candidate without a normalized name SHALL NOT be proposed.

#### Scenario: Name and extension case
- **WHEN** `2020/05/IMG_1234.JPG` was captured at 2020-05-12 14:30:15
- **THEN** the proposed name is `20200512-143015.IMG_1234.jpg`

#### Scenario: Spaces and mojibake
- **WHEN** `2006/12/Obraz Å¼Ã³Å‚w.JPG` was captured at 2006-12-24 18:00:00
- **THEN** the proposed name is `20061224-180000.Obraz_żółw.jpg`

#### Scenario: Collision with an existing file
- **WHEN** `2020/05/20200512-143015.IMG_1234.jpg` already exists and `2020/05/IMG_1234.JPG` was captured at 2020-05-12 14:30:15
- **THEN** the proposed name is `20200512-143015-1.IMG_1234.jpg`

### Requirement: Files whose capture month contradicts their folder are reported as misplaced

A rename candidate whose capture month is not allowed for its folder SHALL NOT receive a proposed name. It SHALL be reported as misplaced with its relative path and capture date and time, and with the `yyyy/MM` folder that matches its capture date for the month zone or the allowed months for an event folder. A file with a date prefix whose prefix month is not allowed SHALL be reported as misplaced in the same way, with the prefix as its date source and without reading metadata.

#### Scenario: Wrong month folder
- **WHEN** `2020/05/IMG_9.jpg` has a capture date of 2019-03-02 10:00:00
- **THEN** it is in the misplaced list with expected folder `2019/03`
- **AND** it is not in the rename-candidate list

#### Scenario: Event folder outside its two months
- **WHEN** `2003/08/wakacje/IMG_7.jpg` has a capture date of 2003-10-01 09:00:00
- **THEN** it is in the misplaced list with allowed months `2003/08` and `2003/09`

#### Scenario: Prefixed file in the wrong month
- **WHEN** the index holds `2006/12/20070101-005257.DSCN1853.mov`
- **THEN** it is in the misplaced list with capture time 2007-01-01 00:52:57, expected folder `2007/01` and the file name as date source

### Requirement: Bounded, deterministic candidate lists

Files SHALL be examined in ascending relative-path order. The rename-candidate, misplaced and format-fix lists SHALL each hold at most the first 100 qualifying files in that order and SHALL each be marked truncated when a 101st qualifying file exists. Examination of metadata MAY stop once the rename-candidate and misplaced lists are both truncated; the response SHALL NOT report a total count for those two lists. The format-fix list SHALL report its total count.

#### Scenario: More than twenty qualifying files
- **WHEN** a root has 130 files that qualify for a proposed name
- **THEN** the rename-candidate list holds the 100 with the lowest relative paths
- **AND** the response indicates that the list was truncated

#### Scenario: Stable lists without changes
- **WHEN** two recomputations run with no filesystem changes between them
- **THEN** both produce the same lists in the same order

### Requirement: Candidate lists follow index changes

The lists SHALL be recomputed after each full index pass, each light pass that changes the index, and each MCP mutation. Index traversal SHALL NOT wait for metadata reading. A change to a root's index while its lists are being computed SHALL, except for files found by the first full pass, abandon that computation and start a new one from the current index once the changes settle; capture dates already read SHALL NOT be read again for unchanged files.

#### Scenario: Renamed file leaves the list
- **WHEN** a listed candidate is renamed to its proposed name and the index reflects the rename
- **THEN** a later response no longer lists it and the next qualifying file can take its place

#### Scenario: New file appears in the list
- **WHEN** a new qualifying file is added to a month folder and the index reflects it
- **THEN** a later response includes it if it falls within the first 100 in path order

#### Scenario: File found by a light pass
- **WHEN** a light pass adds a qualifying file to the index
- **THEN** the lists are recomputed after the index change settles, without waiting for a full pass

#### Scenario: Renames during the first computation
- **WHEN** the root's first computation is still examining files and the user renames all ten listed candidates to their proposed names
- **THEN** once the renames settle, a new computation starts from the current index, and a later response lists the next qualifying files in path order without waiting for the first computation to examine every file

#### Scenario: Restarted computation reuses read dates
- **WHEN** a computation is abandoned because the index changed and a new one starts
- **THEN** files whose size and modification time are unchanged and whose capture date was already read are not read again

### Requirement: Rename candidate tool

The server SHALL expose `get_rename_candidates()` that returns, for the configured root, the rename-candidate list, the misplaced list and the format-fix list, a truncation flag for each, the total number of format fixes, the index revision the lists were computed from and whether they reflect a verified index and the current revision. It SHALL rename nothing and SHALL NOT disclose absolute host paths. It SHALL omit any entry whose relative path the index no longer holds.

#### Scenario: Lists are returned with freshness
- **WHEN** a client calls the tool while the root is verified and its lists are up to date
- **THEN** the response contains the three lists, their truncation flags and the format-fix total, and indicates that they match the current index revision

#### Scenario: Lists while scanning or recomputing
- **WHEN** a client calls the tool while the root is still being scanned or the lists are being recomputed
- **THEN** the response returns the most recent lists, if any, and states that they are not yet current

#### Scenario: Partial results during the first computation
- **WHEN** a client calls the tool while the root's first computation is still examining candidates, whether or not the first full pass has ended
- **THEN** the response returns the lists found so far and states that they are not yet current

#### Scenario: Totals and flags while scanning
- **WHEN** a client calls the tool while the first full pass is still running
- **THEN** the format-fix total and the truncation flags describe only the files examined so far, and the response states that the index is not verified

#### Scenario: Renamed entry is not returned
- **WHEN** a listed file has been renamed or moved and the index reflects it, but the lists have not yet been recomputed
- **THEN** the response does not contain an entry for its old relative path, and the lists stay marked as not current

#### Scenario: Unknown root
- **WHEN** a client still passes a `root_id` argument, as clients written for several roots did
- **THEN** the argument has no effect, the response describes the configured root and contains no root identifier

#### Scenario: Read-only
- **WHEN** the tool is called
- **THEN** no file is renamed, moved or modified

### Requirement: Metadata reading stays safe and bounded

Metadata SHALL be read only for rename candidates and for the source of a `rename_media_file` call in a dated zone that has no date prefix, only from regular files inside the root after the same link and confinement checks that existing tools apply, and never written. Results SHALL be cached in memory per file by size and modification time and SHALL NOT be persisted. If exiftool is unavailable, the tool SHALL report an explicit error while the rest of the server keeps working.

#### Scenario: Unchanged file is not read again
- **WHEN** lists are recomputed and a candidate's size and modification time are unchanged since its metadata was read
- **THEN** its metadata is not read again

#### Scenario: Candidate became a link
- **WHEN** a candidate path is a symbolic link or reparse point when its metadata would be read
- **THEN** its metadata is not read and it appears in neither list

#### Scenario: exiftool missing
- **WHEN** exiftool cannot be started
- **THEN** `get_rename_candidates` reports that metadata reading is unavailable
- **AND** indexing and all other tools keep working, except that `rename_media_file` refuses renames that need a capture date

### Requirement: Time zone configuration

The configuration SHALL accept an optional top-level `timezone` with an IANA time zone name, defaulting to `Europe/Warsaw`. Existing configurations without it SHALL remain valid. An unknown time zone or a non-string value SHALL produce a configuration error before background indexing starts.

#### Scenario: Default time zone
- **WHEN** the configuration has no `timezone` key
- **THEN** UTC capture times are converted to `Europe/Warsaw`

#### Scenario: Invalid time zone
- **WHEN** `timezone` is `"Mars/Olympus"` or a number
- **THEN** the server reports a configuration error before starting background indexing

### Requirement: Dated folder zones

The dated library SHALL consist of two zones with a date-prefix naming rule: files directly in a root-level `yyyy/MM` folder, and files directly in one subfolder of such a folder (`yyyy/MM/<folder>/<file>`), called an event folder. Files directly in a root-level `yyyy` folder, and files nested deeper than one level below `yyyy/MM`, SHALL be in a reserved zone with no naming rule yet. All other files SHALL have no naming rule.

#### Scenario: Zone of each path
- **WHEN** the index holds `2003/08/HPIM0225.JPG`, `2003/08/wakacje/HPIM0230.JPG`, `2003/HPIM0001.JPG`, `2003/08/wakacje/dzien1/a.jpg` and `dokumenty/skan 01.PDF`
- **THEN** the first is in the month zone, the second in the event zone, the third and fourth in the reserved zone, and the fifth has no naming rule

#### Scenario: Invalid month folders are not dated
- **WHEN** the index holds `2003/13/a.jpg` or `2003/8/a.jpg`
- **THEN** neither file is in a dated zone

### Requirement: Allowed capture months per folder

A file in the month zone SHALL have an allowed capture month equal to its `yyyy/MM` folder. A file in an event folder SHALL have two allowed capture months: its `yyyy/MM` folder and the following month, where December is followed by January of the next year.

#### Scenario: Month folder allows only its month
- **WHEN** a file in `2003/08` has a capture date in September 2003
- **THEN** its capture month is not allowed

#### Scenario: Event folder allows the next month
- **WHEN** a file in `2003/08/wakacje` has a capture date of 2003-09-03
- **THEN** its capture month is allowed

#### Scenario: Year boundary
- **WHEN** a file in `2006/12/sylwester` has a capture date of 2007-01-01 00:52:57
- **THEN** its capture month is allowed

### Requirement: Normalized stem

The normalized stem SHALL be derived from the original name without its final extension: first repair mis-decoded UTF-8, then apply Unicode NFC, then remove leading and trailing whitespace, then replace every run of whitespace with a single `_`. Other characters SHALL be kept unchanged, including letters with diacritics. A stem that is empty after this SHALL have no normalized name.

#### Scenario: Spaces become single underscores
- **WHEN** the original name is `Moje   wakacje.JPG` or `Obraz 002  .jpg`
- **THEN** the normalized stems are `Moje_wakacje` and `Obraz_002`

#### Scenario: Leading and trailing whitespace is removed
- **WHEN** the original name is ` foto .jpg` or a name whose stem contains a no-break space between words
- **THEN** the leading and trailing whitespace is removed and the no-break space is treated as whitespace

#### Scenario: Empty stem
- **WHEN** the original name is `   .jpg`
- **THEN** the file has no normalized name

#### Scenario: Diacritics are kept
- **WHEN** the original name is `Kraków żółw.jpg`
- **THEN** the normalized stem is `Kraków_żółw`

### Requirement: Mis-decoded UTF-8 names are repaired

A stem SHALL be repaired when it is UTF-8 text that was decoded as Windows-1252: its characters, mapped back to Windows-1252 bytes, with the five bytes that Windows-1252 leaves undefined mapped to the C1 control characters of the same value, decode as valid UTF-8 to a different text. Otherwise the stem SHALL be kept. Stems whose garbled characters were replaced by U+FFFD SHALL NOT be repaired.

#### Scenario: Garbled Polish letters
- **WHEN** the stem is `Obraz Å¼Ã³Å‚w` or `zaÅ¼Ã³Å‚Ä‡ gÄ™Å›lÄ… jaÅºÅ„`
- **THEN** the repaired stems are `Obraz żółw` and `zażółć gęślą jaźń`

#### Scenario: Undefined Windows-1252 byte
- **WHEN** the stem is `Å` followed by U+0081, then `Ã³dÅº`
- **THEN** the repaired stem is `Łódź`

#### Scenario: Correct names are not changed
- **WHEN** the stem is `IMG_1234`, `Café`, `żółw` or `Å�Ã³dÅº`, where `�` is U+FFFD
- **THEN** it is kept unchanged

### Requirement: Normalized file name

The normalized name of a file in a dated zone SHALL be a date and time as `yyyyMMdd-HHmmss` (24-hour), an optional `-N` suffix, a dot, the normalized stem, and the original final extension in lower case. The date SHALL be the capture date for a file without a date prefix and the date in its prefix for a file that has one. The suffix SHALL be the lowest `N` that makes the name unique among the other files of the folder, ignoring case, and SHALL be omitted when the name without it is free.

#### Scenario: Name from the capture date
- **WHEN** `2003/08/HPIM0225.JPG` was captured at 2003-08-25 15:56:28
- **THEN** its normalized name is `20030825-155628.HPIM0225.jpg`

#### Scenario: Spaces and extension in one name
- **WHEN** `2006/10/Obraz 002.JPG` was captured at 2006-10-19 08:22:40
- **THEN** its normalized name is `20061019-082240.Obraz_002.jpg`

#### Scenario: Prefixed name keeps its date
- **WHEN** a folder holds `20061019-082240.Obraz 002.JPG`
- **THEN** its normalized name is `20061019-082240.Obraz_002.jpg`, whatever its embedded capture date is

#### Scenario: Collision with another file
- **WHEN** `2020/05/20200512-143015.IMG_1234.jpg` already exists and `2020/05/IMG_1234.JPG` was captured at 2020-05-12 14:30:15
- **THEN** the normalized name of `IMG_1234.JPG` is `20200512-143015-1.IMG_1234.jpg`

#### Scenario: A file does not collide with itself
- **WHEN** a folder holds only `20200512-143015.IMG_1234.JPG`
- **THEN** its normalized name is `20200512-143015.IMG_1234.jpg`, without a suffix

### Requirement: Files with a date prefix that are not normalized are listed as format fixes

A file in a dated zone whose name has a date prefix followed by a stem and an extension, whose name differs from its normalized name, and whose prefix month is allowed for its folder SHALL be listed as a format fix with its relative path and normalized name. Format fixes SHALL be found from indexed paths alone, without reading file contents. The response SHALL report the total number of format fixes in the root.

#### Scenario: Prefixed name with spaces
- **WHEN** the index holds `2006/10/20061019-082240.Obraz 002.jpg`
- **THEN** it is listed as a format fix with the name `20061019-082240.Obraz_002.jpg`

#### Scenario: Already normalized name
- **WHEN** the index holds `2003/08/20030825-155628.HPIM0225.jpg` and no other file in the folder has a name differing only in case
- **THEN** it is not listed in any group

#### Scenario: Only a word after the prefix
- **WHEN** the index holds `2020/05/20200501-120000.JPG` or `2020/05/20200512-230000.README`
- **THEN** neither is listed as a format fix, and `rename_media_file` refuses to rename them

#### Scenario: Two fixes in one folder
- **WHEN** the index holds `2020/05/20200501-120000-1.a b.jpg` and `2020/05/20200501-120000.a b.jpg`
- **THEN** their format fixes are `20200501-120000.a_b.jpg` and `20200501-120000-1.a_b.jpg`, and no format fix or rename proposal in a folder repeats another's name

#### Scenario: Total count
- **WHEN** a root has 113 format fixes
- **THEN** the format-fix list holds the first 100 in path order, is marked truncated, and the total is 113

### Requirement: rename_media_file accepts only the normalized name in dated zones

In a dated zone, `rename_media_file` SHALL accept a rename only when the destination equals the source's normalized name, computed against the live folder at the time of the call, or that name with another `-N` suffix not used in the folder. It SHALL refuse the rename, with an explicit error that names the expected name when one exists, when the source is already normalized, has no normalized name, or has a capture or prefix month that is not allowed for its folder.

#### Scenario: Applying a proposal
- **WHEN** a client renames `2003/08/HPIM0225.JPG`, captured at 2003-08-25 15:56:28, to `20030825-155628.HPIM0225.jpg`
- **THEN** the rename succeeds

#### Scenario: Suffixed proposals applied in any order
- **WHEN** `2020/05/a.jpg` and `2020/05/a .jpg` were both captured at 2020-05-12 14:30:15 and a client first renames `a .jpg` to `20200512-143015-1.a.jpg`
- **THEN** the rename succeeds, and renaming `a.jpg` to `20200512-143015.a.jpg` afterwards succeeds too

#### Scenario: Wrong date in the destination
- **WHEN** a client renames `2003/08/HPIM0225.JPG`, captured at 2003-08-25 15:56:28, to `20030825-120000.HPIM0225.jpg`
- **THEN** the rename is refused and the error names `20030825-155628.HPIM0225.jpg`

#### Scenario: Destination keeps spaces or upper-case extension
- **WHEN** a client renames `2006/10/Obraz 002.JPG` to `20061019-082240.Obraz 002.JPG`
- **THEN** the rename is refused

#### Scenario: Free-form name in a dated folder
- **WHEN** a client renames `2003/08/HPIM0225.JPG` to `plaża.jpg`
- **THEN** the rename is refused

#### Scenario: Format fix
- **WHEN** a client renames `2006/10/20061019-082240.Obraz 002.jpg` to `20061019-082240.Obraz_002.jpg`
- **THEN** the rename succeeds without reading the file's metadata

#### Scenario: Extension-case-only fix on a case-insensitive filesystem
- **WHEN** a client renames `2003/08/20030825-155628.HPIM0225.JPG` to `20030825-155628.HPIM0225.jpg` on a filesystem that ignores case
- **THEN** the rename succeeds and the file's name on disk has the lower-case extension

#### Scenario: Already normalized source
- **WHEN** a client renames `2003/08/20030825-155628.HPIM0225.jpg` to any other name
- **THEN** the rename is refused

#### Scenario: Misplaced file
- **WHEN** a client renames `2006/12/Obraz 036.jpg`, captured on 2006-10-12, to `20061012-091554.Obraz_036.jpg`
- **THEN** the rename is refused because October is not allowed in `2006/12`

#### Scenario: Event folder with next-month capture
- **WHEN** a client renames `2003/08/wakacje/HPIM0300.JPG`, captured at 2003-09-02 10:00:00, to `20030902-100000.HPIM0300.jpg`
- **THEN** the rename succeeds

### Requirement: Rename check reads the capture date

For a source without a date prefix, `rename_media_file` SHALL determine the capture date as `get_rename_candidates` does. It SHALL use a cached result when the file's size and modification time are unchanged and otherwise read that one file's metadata. The rename SHALL be refused when the file has no usable capture date or metadata reading is unavailable.

#### Scenario: Cached date is reused
- **WHEN** a client applies a proposal that `get_rename_candidates` just returned and the file is unchanged
- **THEN** the file's metadata is not read again

#### Scenario: No usable date
- **WHEN** a client renames a file without a date prefix whose metadata has no usable date tag
- **THEN** the rename is refused

#### Scenario: exiftool missing
- **WHEN** exiftool cannot be started and a client renames a file without a date prefix in a dated zone
- **THEN** the rename is refused with an error saying metadata reading is unavailable
- **AND** a format fix of a prefixed file still succeeds

### Requirement: rename_media_file refuses renames in the reserved zone

`rename_media_file` SHALL refuse every rename whose source is in the reserved zone, with an explicit error saying that no naming rule is defined there yet.

#### Scenario: File directly in a year folder
- **WHEN** a client renames `2003/HPIM0001.JPG` to any name
- **THEN** the rename is refused

#### Scenario: File nested below an event folder
- **WHEN** a client renames `2003/08/wakacje/dzien1/a.jpg` to any name
- **THEN** the rename is refused

### Requirement: Renames outside the dated library are unrestricted

Outside the dated and reserved zones, `rename_media_file` SHALL accept any same-folder rename that it accepted before this change, with its existing confinement, link and no-overwrite checks.

#### Scenario: Free rename elsewhere
- **WHEN** a client renames `dokumenty/skan 01.PDF` to `dokumenty/skan_01.pdf`
- **THEN** the rename succeeds

### Requirement: Local-time camera configuration

The configuration SHALL accept an optional top-level `quicktime_local_time`: a list of objects, each with exactly a non-empty string `make` and a non-empty string `model`. It defaults to an empty list, and existing configurations without it SHALL remain valid. Any other shape SHALL produce a configuration error before background indexing starts.

#### Scenario: Key absent
- **WHEN** the configuration has no `quicktime_local_time` key
- **THEN** the server starts and converts QuickTime dates of every camera from UTC

#### Scenario: Valid list
- **WHEN** `quicktime_local_time` is `[{"make": "NIKON DIGITAL CAMERA", "model": "S3"}]`
- **THEN** the server starts and treats QuickTime dates of that camera as local time

#### Scenario: Malformed list
- **WHEN** `quicktime_local_time` is not a list, or an entry is not an object, lacks `make` or `model`, has another key, or has an empty or non-string value
- **THEN** the server reports a configuration error before starting background indexing

### Requirement: Camera make and model are read with the date tags

For every file whose capture date is read, the server SHALL also read the camera make and model embedded in the file, from any metadata group that reports them, in the same metadata read. A file matches a listed camera when any reported make and any reported model equal that entry's `make` and `model`, ignoring case and surrounding whitespace. Make and model SHALL be compared as text, as they are written in the file, so a numeric-looking model such as `1.50` keeps its digits.

#### Scenario: Make and model from a maker-specific group
- **WHEN** a video reports its make and model only in the camera maker's own metadata group
- **THEN** they are used to match the file against `quicktime_local_time`

#### Scenario: Numeric-looking model
- **WHEN** `quicktime_local_time` lists make `Acme` and model `1.50`, and a video reports model `1.50`
- **THEN** the file matches the listed camera

#### Scenario: No additional reads
- **WHEN** the capture dates of a batch of candidates are read
- **THEN** make and model come from the same metadata read, and unchanged files are still not read again

### Requirement: A stem that repeats the name date is left out

When a file in a dated zone has an extension and nothing remains of its normalized stem after the matching leading day and time are left out, its normalized name SHALL be the name date as `yyyyMMdd-HHmmss`, the optional `-N` suffix and the original final extension in lower case, without a stem. A file without an extension SHALL keep its stem in that case. Proposals, format fixes and `rename_media_file` SHALL all use this name.

#### Scenario: Stem that repeats the capture date
- **WHEN** `2026/12/20261202_230315.JPG` was captured at 2026-12-02 23:03:15
- **THEN** its normalized name is `20261202-230315.jpg`, it is proposed under that name, and `rename_media_file` accepts that name

#### Scenario: Stem that repeats only the day
- **WHEN** `2026/12/20261202.jpg` was captured at 2026-12-02 23:03:15
- **THEN** its normalized name is `20261202-230315.jpg`

#### Scenario: Short name collides with another file
- **WHEN** `2026/12/20261202-230315.jpg` already exists and `2026/12/20261202_230315.jpg` was captured at 2026-12-02 23:03:15
- **THEN** the normalized name of `20261202_230315.jpg` is `20261202-230315-1.jpg`

#### Scenario: Stem date differs from the capture date
- **WHEN** `2026/12/20261202_230315.jpg` was captured at 2026-12-02 23:03:17
- **THEN** its normalized name is `20261202-230317.20261202_230315.jpg`

#### Scenario: Stem with more than the date
- **WHEN** `2026/12/20261202_230315_001.jpg` or `2026/12/Foto_20261202_230315.jpg` was captured at 2026-12-02 23:03:15
- **THEN** its normalized name keeps what is not a matching leading date: `20261202-230315.001.jpg` or `20261202-230315.Foto_20261202_230315.jpg`

#### Scenario: Name without an extension
- **WHEN** `2026/12/20261202_230315` was captured at 2026-12-02 23:03:15
- **THEN** its normalized name is `20261202-230315.20261202_230315`

#### Scenario: Name renamed under the earlier rule
- **WHEN** the index holds `2026/12/20261202-230315.20261202_230315.jpg`
- **THEN** it is listed as a format fix with the name `20261202-230315.jpg`, and `rename_media_file` accepts that rename

#### Scenario: Short name is left as it is
- **WHEN** the index holds `2026/12/20261202-230315.jpg`
- **THEN** it is not listed in any group, and `rename_media_file` refuses to rename it

### Requirement: A leading day that matches the name date is left out

When the stem starts with the day of the normalized name's date as `yyyyMMdd`, followed by separators or the end of the stem, the normalized name SHALL use the stem without that day and those separators. Only `_` and `-` are separators; whitespace next to the day SHALL keep the stem, judged before whitespace is replaced by `_`. This SHALL be repeated while the rest starts with the same day. Any other stem SHALL be kept, except as the next two requirements allow.

#### Scenario: Day before a camera name
- **WHEN** `2006/10/20061020_DSCN1111.MOV` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.DSCN1111.mov`, it is proposed under that name, and `rename_media_file` accepts that name

#### Scenario: Space after the day
- **WHEN** `2006/10/20061020 Wakacje.jpg` or `2006/10/20061020 - Wakacje.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name keeps the stem: `20061020-201154.20061020_Wakacje.jpg` or `20061020-201154.20061020_-_Wakacje.jpg`

#### Scenario: Prefixed name whose underscore was a space
- **WHEN** the index holds `2006/10/20061020-201154.20061020_Wakacje.jpg`
- **THEN** it is listed as a format fix with the name `20061020-201154.Wakacje.jpg`

#### Scenario: Day differs from the capture date
- **WHEN** `2006/10/20061020_DSCN1111.MOV` was captured at 2006-10-21 00:30:00
- **THEN** its normalized name is `20061021-003000.20061020_DSCN1111.mov`

#### Scenario: No separator after the day
- **WHEN** `2006/10/200610201234.jpg`, `2006/10/20061020DSCN1111.jpg` or `2006/10/20061020.DSCN1111.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name keeps the stem: `20061020-201154.200610201234.jpg`, `20061020-201154.20061020DSCN1111.jpg` or `20061020-201154.20061020.DSCN1111.jpg`

#### Scenario: Repeated day
- **WHEN** `2006/10/20061020_20061020_DSCN1111.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.DSCN1111.jpg`

#### Scenario: Name renamed with a repeated day
- **WHEN** the index holds `2006/10/20061020-201154.20061020_DSCN1111.mov`
- **THEN** it is listed as a format fix with the name `20061020-201154.DSCN1111.mov`, and `rename_media_file` accepts that rename

#### Scenario: Result is stable
- **WHEN** the index holds `2006/10/20061020-201154.DSCN1111.mov`
- **THEN** it is not listed in any group

### Requirement: A leading day written as ddMMyyyy is left out when it matches

A leading day written as `ddMMyyyy` SHALL be treated like a leading `yyyyMMdd` day, with the same rules for separators, whitespace, a following time and repetition, when it equals the day of the name date. A `ddMMyyyy` day that differs from the name date SHALL keep the stem.

#### Scenario: Nothing but the day
- **WHEN** `2008/08/04082008.jpg` was captured at 2008-08-04 21:08:38
- **THEN** its normalized name is `20080804-210838.jpg`, it is proposed under that name, and `rename_media_file` accepts that name

#### Scenario: Day before a camera name
- **WHEN** `2008/08/04082008_DSCN1111.jpg` was captured at 2008-08-04 21:08:38
- **THEN** its normalized name is `20080804-210838.DSCN1111.jpg`

#### Scenario: Day differs from the capture date
- **WHEN** `2008/08/04082008.jpg` was captured at 2008-08-05 00:10:00
- **THEN** its normalized name is `20080805-001000.04082008.jpg`

#### Scenario: Space after the day
- **WHEN** `2008/08/04082008 Wakacje.jpg` was captured at 2008-08-04 21:08:38
- **THEN** its normalized name keeps the stem: `20080804-210838.04082008_Wakacje.jpg`

### Requirement: A counter in parentheses after a matching leading day is kept without the day

When a matching leading day, in either form, is directly followed by one or more digits in parentheses, the normalized name SHALL use the stem without the day and the parentheses, keeping the digits and whatever follows the closing parenthesis. Parentheses that hold anything but digits, or a day that does not match, SHALL keep the stem.

#### Scenario: Counter after a yyyyMMdd day
- **WHEN** `2008/08/20080805(002).jpg` was captured at 2008-08-05 18:15:58
- **THEN** its normalized name is `20080805-181558.002.jpg`, it is proposed under that name, and `rename_media_file` accepts that name

#### Scenario: Counter after a ddMMyyyy day
- **WHEN** `2008/08/04082008(002).jpg` was captured at 2008-08-04 21:09:07
- **THEN** its normalized name is `20080804-210907.002.jpg`

#### Scenario: Text after the counter
- **WHEN** `2008/08/20080805(002)_plaza.jpg` was captured at 2008-08-05 18:15:58
- **THEN** its normalized name is `20080805-181558.002_plaza.jpg`

#### Scenario: Parentheses without a number
- **WHEN** `2008/08/20080805(kopia).jpg` was captured at 2008-08-05 18:15:58
- **THEN** its normalized name keeps the stem: `20080805-181558.20080805(kopia).jpg`

#### Scenario: Counter after a day that differs
- **WHEN** `2008/08/20080805(002).jpg` was captured at 2008-08-06 00:10:00
- **THEN** its normalized name keeps the stem: `20080806-001000.20080805(002).jpg`

#### Scenario: Name renamed with a day before a counter
- **WHEN** the index holds `2008/08/20080805-181558.20080805(002).jpg`
- **THEN** it is listed as a format fix with the name `20080805-181558.002.jpg`, and `rename_media_file` accepts that rename

#### Scenario: Result is stable
- **WHEN** the index holds `2008/08/20080805-181558.002.jpg`
- **THEN** it is not listed in any group

### Requirement: A full time after the leading day is left out when it matches

When a leading day is followed by separators and exactly 6 digits, the day, the digits and the separators after them SHALL be left out if the day and the digits as `HHmmss` are within one second of the name date and the digits end at a separator or the end of the stem; otherwise the stem SHALL be kept. A number of any other length SHALL be kept.

#### Scenario: Full time that matches
- **WHEN** `2006/10/20061020_201154_001.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.001.jpg`

#### Scenario: Full time one second off
- **WHEN** `2006/10/20061020_201155_001.jpg` or `2006/10/20061020_201153_001.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.001.jpg`

#### Scenario: Full time one second off across midnight
- **WHEN** `2006/10/20061021_000000_x.jpg` was captured at 2006-10-20 23:59:59
- **THEN** its normalized name is `20061020-235959.x.jpg`

#### Scenario: Next day without its time
- **WHEN** `2006/10/20061021_x.jpg` or `2006/10/20061021_000001_x.jpg` was captured at 2006-10-20 23:59:59
- **THEN** its normalized name keeps the stem: `20061020-235959.20061021_x.jpg` or `20061020-235959.20061021_000001_x.jpg`

#### Scenario: Full time that differs
- **WHEN** `2006/10/20061020_201156_001.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.20061020_201156_001.jpg`

#### Scenario: Full time without a separator after it
- **WHEN** `2006/10/20061020_201154(0).jpg` or `2006/10/20061020_201155 001.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name keeps the stem: `20061020-201154.20061020_201154(0).jpg` or `20061020-201154.20061020_201155_001.jpg`

#### Scenario: Space after the separator that follows the time
- **WHEN** `2006/10/20061020_201154_ foo.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name keeps the stem: `20061020-201154.20061020_201154__foo.jpg`

#### Scenario: Shorter number
- **WHEN** `2006/10/20061020_20.jpg`, `2006/10/20061020_2011.jpg` or `2006/10/20061020_0012.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.20.jpg`, `20061020-201154.2011.jpg` or `20061020-201154.0012.jpg`

### Requirement: A day range at the start of a stem is kept

When a matching leading day is followed by separators that include a `-` and then by digits, the stem SHALL be kept, including the day, unless those digits are the matching full time or the same day again.

#### Scenario: Range of days
- **WHEN** `2006/10/20061020-21_Wycieczka.jpg` was captured at 2006-10-20 21:15:00
- **THEN** its normalized name is `20061020-211500.20061020-21_Wycieczka.jpg`

#### Scenario: Range of full dates
- **WHEN** `2006/10/20061020-20061022_Wycieczka.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.20061020-20061022_Wycieczka.jpg`

#### Scenario: Range written with spaces
- **WHEN** `2006/10/20061020 - 20061022 Wycieczka.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.20061020_-_20061022_Wycieczka.jpg`, and a file with that name is not listed as a format fix

#### Scenario: Matching time after a hyphen
- **WHEN** `2006/10/20061020-201154_DSCN1111.jpg` was captured at 2006-10-20 20:11:54
- **THEN** its normalized name is `20061020-201154.DSCN1111.jpg`

### Requirement: A stem of only the day and full time may hold a space

A stem that is only the matching day and the matching full time with whitespace between them SHALL be left out as if an `_` separated them.

#### Scenario: Space between the day and the full time
- **WHEN** `2026/12/20261202 230315.jpg` was captured at 2026-12-02 23:03:15
- **THEN** its normalized name is `20261202-230315.jpg`

### Requirement: A leading date and time written by a phone camera or recorder is left out when it matches

A stem that starts with `IMG_yyyyMMdd_HHmmss`, `VID_yyyyMMdd_HHmmss` or `data-yyyy-M-d-H-m-s` (one or two digits per field after the year), with no digit after the seconds, SHALL be judged as if that part were `yyyyMMdd_HHmmss`, including the one-second tolerance. A matching date SHALL be left out with the word before it; a kept stem SHALL stay as written.

#### Scenario: Android camera name that matches
- **WHEN** `2011/11/IMG_20111116_230041.jpg` was captured at 2011-11-16 23:00:40
- **THEN** its normalized name is `20111116-230040.jpg`, it is proposed under that name, and `rename_media_file` accepts that name

#### Scenario: Android camera name with more after the time
- **WHEN** `2011/11/IMG_20111116_230040_HDR.jpg` was captured at 2011-11-16 23:00:40
- **THEN** its normalized name is `20111116-230040.HDR.jpg`

#### Scenario: Android camera name two seconds off
- **WHEN** `2011/11/IMG_20111116_230048.jpg` was captured at 2011-11-16 23:00:46
- **THEN** its normalized name keeps the stem: `20111116-230046.IMG_20111116_230048.jpg`

#### Scenario: Android camera name with a day alone
- **WHEN** `2011/11/IMG_20111116.jpg` was captured at 2011-11-16 23:00:40
- **THEN** its normalized name keeps the stem: `20111116-230040.IMG_20111116.jpg`

#### Scenario: Recorder name without leading zeros
- **WHEN** `2011/11/data-2011-11-6-17-50-58.3gp` was captured at 2011-11-06 17:50:59
- **THEN** its normalized name is `20111106-175059.3gp`

#### Scenario: Recorder name with seconds followed by a digit
- **WHEN** `2011/11/data-2011-11-6-17-50-588.3gp` was captured at 2011-11-06 17:50:58
- **THEN** its normalized name keeps the stem: `20111106-175058.data-2011-11-6-17-50-588.3gp`

#### Scenario: Name renamed with the long stem
- **WHEN** the index holds `2011/11/20111116-230040.IMG_20111116_230041.jpg` or `2011/11/20111106-175059.data-2011-11-6-17-50-58.3gp`
- **THEN** it is listed as a format fix with the name `20111116-230040.jpg` or `20111106-175059.3gp`, and `rename_media_file` accepts that rename

### Requirement: A leading date and time written as yyyy-MM-dd HH.mm.ss is left out when it matches

A stem that starts with a date and time written as `yyyy-MM-dd`, one run of whitespace or `_`, and `HH.mm.ss`, with no digit right after the seconds, SHALL be judged as if that part were written `yyyyMMdd_HHmmss`, under the rules for a leading day and a full time after it, including the one-second tolerance. When the stem is kept, it SHALL be kept as it was written.

#### Scenario: Nothing but the matching date and time
- **WHEN** `2010/08/2010-08-28 17.59.38.jpg` was captured at 2010-08-28 17:59:38
- **THEN** its normalized name is `20100828-175938.jpg`, it is proposed under that name, and `rename_media_file` accepts that name

#### Scenario: Matching date and time before a camera name
- **WHEN** `2010/08/2010-08-28 17.59.38_DSCN1111.jpg` was captured at 2010-08-28 17:59:38
- **THEN** its normalized name is `20100828-175938.DSCN1111.jpg`

#### Scenario: Time one second off
- **WHEN** `2010/08/2010-08-27 17.19.26.jpg` was captured at 2010-08-27 17:19:25
- **THEN** its normalized name is `20100827-171925.jpg`

#### Scenario: Time differs by two seconds
- **WHEN** `2010/08/2010-08-27 17.19.27.jpg` was captured at 2010-08-27 17:19:25
- **THEN** its normalized name keeps the stem: `20100827-171925.2010-08-27_17.19.27.jpg`

#### Scenario: Day differs from the capture date
- **WHEN** `2010/08/2010-08-28 17.59.38.jpg` was captured at 2010-08-29 00:10:00
- **THEN** its normalized name keeps the stem: `20100829-001000.2010-08-28_17.59.38.jpg`

#### Scenario: Date without a time
- **WHEN** `2010/08/2010-08-28.jpg` or `2010/08/2010-08-28 Wakacje.jpg` was captured at 2010-08-28 17:59:38
- **THEN** its normalized name keeps the stem: `20100828-175938.2010-08-28.jpg` or `20100828-175938.2010-08-28_Wakacje.jpg`

#### Scenario: Name renamed with the long stem
- **WHEN** the index holds `2010/08/20100828-175938.2010-08-28_17.59.38.jpg` or `2010/08/20100827-171925.2010-08-27_17.19.26.jpg`
- **THEN** it is listed as a format fix with the name `20100828-175938.jpg` or `20100827-171925.jpg`, and `rename_media_file` accepts that rename

#### Scenario: Seconds followed by a digit
- **WHEN** `2010/08/2010-08-28 17.59.385.jpg` was captured at 2010-08-28 17:59:38
- **THEN** its normalized name keeps the stem: `20100828-175938.2010-08-28_17.59.385.jpg`

### Requirement: A number after a dot that ends a matching leading day is kept as a counter

When a matching leading day, in either form, is directly followed by a `.` and one or more digits that end the stem, the normalized name SHALL use those digits as the stem, without the day and the dot. A dot followed by anything else, or a day that does not match, SHALL keep the stem.

#### Scenario: Counter after a dot
- **WHEN** `2010/08/20100826.2.JPG` was captured at 2010-08-26 18:35:04
- **THEN** its normalized name is `20100826-183504.2.jpg`, it is proposed under that name, and `rename_media_file` accepts that name

#### Scenario: Counter after a ddMMyyyy day
- **WHEN** `2010/08/26082010.3.jpg` was captured at 2010-08-26 18:34:55
- **THEN** its normalized name is `20100826-183455.3.jpg`

#### Scenario: Text after the dot
- **WHEN** `2010/08/20100826.DSCN1111.jpg` or `2010/08/20100826.2_kopia.jpg` was captured at 2010-08-26 18:35:04
- **THEN** its normalized name keeps the stem: `20100826-183504.20100826.DSCN1111.jpg` or `20100826-183504.20100826.2_kopia.jpg`

#### Scenario: Counter after a day that differs
- **WHEN** `2010/08/20100826.2.jpg` was captured at 2010-08-27 00:10:00
- **THEN** its normalized name keeps the stem: `20100827-001000.20100826.2.jpg`

#### Scenario: Name renamed with a day before a dot counter
- **WHEN** the index holds `2010/08/20100826-183504.20100826.2.jpg`
- **THEN** it is listed as a format fix with the name `20100826-183504.2.jpg`, and `rename_media_file` accepts that rename

#### Scenario: Result is stable
- **WHEN** the index holds `2010/08/20100826-183504.2.jpg`
- **THEN** it is not listed in any group

### Requirement: Candidate lists are available during initial discovery

While the first full pass in this process is running, the server SHALL compute the candidate lists from the files indexed so far and SHALL keep extending them as discovery finds more files, without a tool call. This SHALL include reading capture dates after the rename-candidate list is full, so that misplaced files are found during discovery.

#### Scenario: Proposals before the first pass ends
- **WHEN** the first full pass is still running and has indexed `2006/12/DSCN1835.JPG`, which has a usable capture date in December 2006
- **THEN** a response given before the pass ends lists its proposed name

#### Scenario: Misplaced file before the first pass ends
- **WHEN** the first full pass is still running, more than 100 files already qualify for a proposed name, and a later indexed file has a capture month that contradicts its folder
- **THEN** that file can appear in the misplaced list before the pass ends

#### Scenario: Files found later are added
- **WHEN** a computation over the files found so far has finished and discovery has indexed more qualifying files since
- **THEN** a further computation includes them without waiting for the pass to end

#### Scenario: Listed file is renamed or moved during discovery
- **WHEN** a client applies a proposal from a response given while discovery was running
- **THEN** the rename or move is checked and applied like any other, and later responses no longer list the file under its old path

### Requirement: Lists computed during discovery are provisional

Lists from a computation that started before the first full pass ended SHALL NOT be reported as complete or current. Until a computation that started after that pass ended has finished, the response SHALL keep showing the results found so far by the running computation.

#### Scenario: Computation finishes while discovery runs
- **WHEN** a computation over the files found so far finishes before the first full pass ends
- **THEN** the response contains its lists, reports the state `computing` and no computed revision, and is not marked current

#### Scenario: Partial results continue after a provisional computation
- **WHEN** a provisional computation has finished and the next one is still reading capture dates
- **THEN** responses show the entries found so far by the next one, without waiting for it to finish

#### Scenario: Discovery fails
- **WHEN** indexing stops because of an internal failure during the first full pass
- **THEN** the lists of the files found so far are finished and no longer reported as `computing`, and the response states that they are neither verified nor current

#### Scenario: First complete lists
- **WHEN** the first full pass has succeeded and a computation that started after it finishes with no further index changes
- **THEN** the response reports the state `ready`, the revision the lists were computed from, and that they are current

### Requirement: Discovery and unchanged passes do not abandon a computation

Files found by the first full pass in this process, and a later full pass that changes no record, SHALL NOT abandon a running computation; they SHALL cause another computation after it. The end of the first full pass SHALL abandon a running computation, so that a new one covers all indexed files.

#### Scenario: Discovery does not abandon a computation
- **WHEN** the first full pass indexes more files while a computation is reading capture dates
- **THEN** that computation continues to its end, and another one that includes the new files follows

#### Scenario: Rename during discovery restarts the computation
- **WHEN** a listed file is renamed while the first full pass and a computation are both running
- **THEN** the computation is abandoned, and a new one starts once the renames settle, even though discovery keeps finding files

#### Scenario: Full pass without changes does not abandon a computation
- **WHEN** a full pass other than the first ends without changing any record while a computation is running
- **THEN** that computation continues to its end

#### Scenario: End of the first pass restarts the computation
- **WHEN** the first full pass ends while a computation over a part of the library is running
- **THEN** that computation is abandoned and a new one covers all indexed files
