# Spec Delta

## MODIFIED Requirements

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
- **WHEN** `quicktime_local_time` lists make `NIKON` and model `COOLPIX S3`, and a video with that make and model has only QuickTime `CreateDate` `2006:12:31 23:52:57`
- **THEN** the capture time is 2006-12-31 23:52:57 and the file is not misplaced in `2006/12`

#### Scenario: Listed camera, MediaCreateDate fallback
- **WHEN** a video from a listed camera has no QuickTime `CreateDate` but has QuickTime `MediaCreateDate` `2006:12:31 23:52:57`
- **THEN** the capture time is 2006-12-31 23:52:57

#### Scenario: Camera matching ignores case and surrounding spaces
- **WHEN** `quicktime_local_time` lists make `Nikon` and model `COOLPIX S3`, and the file reports make `NIKON ` and model `coolpix s3`
- **THEN** the file's QuickTime dates are used as written

#### Scenario: Unlisted camera is still converted
- **WHEN** `quicktime_local_time` lists only make `NIKON` and model `COOLPIX S3`, and a video reports make `NIKON` and model `COOLPIX S10`, or reports no make or model
- **THEN** its QuickTime `CreateDate` is converted from UTC to the configured time zone

#### Scenario: Other tags are unaffected
- **WHEN** a file from a listed camera has Keys `CreationDate` or EXIF `DateTimeOriginal`
- **THEN** that tag is chosen and interpreted exactly as for any other camera

## ADDED Requirements

### Requirement: Local-time camera configuration

The configuration SHALL accept an optional top-level `quicktime_local_time`: a list of objects, each with exactly a non-empty string `make` and a non-empty string `model`. It defaults to an empty list, and existing configurations without it SHALL remain valid. Any other shape SHALL produce a configuration error before background indexing starts.

#### Scenario: Key absent
- **WHEN** the configuration has no `quicktime_local_time` key
- **THEN** the server starts and converts QuickTime dates of every camera from UTC

#### Scenario: Valid list
- **WHEN** `quicktime_local_time` is `[{"make": "NIKON", "model": "COOLPIX S3"}]`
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
