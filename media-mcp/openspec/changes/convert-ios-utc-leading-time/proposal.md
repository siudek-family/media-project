# Proposal

## Why

OneDrive names iPhone camera uploads `yyyyMMdd_HHmmssfff_iOS.jpg` with the time in UTC, not local time ([Microsoft Q&A](https://learn.microsoft.com/en-gb/answers/questions/1312461/why-does-onedrive-use-gmt-and-not-the-local-time-w), a community answer). The library has two such photos, `2010/03/20100320_105157000_iOS.jpg` and `2013/01/20130121_150239000_iOS.jpg`, each one hour before its capture time in Europe/Warsaw (UTC+1 in winter). Today their proposals keep the stem without the date, `20100320-115157.105157000_iOS.jpg`, which repeats the time in another zone. The user asked to convert that time and leave it out when it matches.

## What Changes

- A stem that starts with `yyyyMMdd_HHmmssfff_iOS` is read as a UTC date and time, converted to the configured `timezone`, and then judged like a leading `yyyyMMdd_HHmmss`, with the existing tolerance: `20130121_150239000_iOS.jpg` captured at 2013-01-21 16:02:39 becomes `20130121-160239.jpg`.
- When it does not match, the stem is kept as written.
- Proposals, format fixes and `rename_media_file` use the configured time zone; the naming functions take it as a parameter that defaults to Europe/Warsaw, the configuration default.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `media-filename-normalization`: a leading iOS UTC date and time is converted before it is compared.

## Impact

- `media_server/normalization.py`: the UTC form in `without_matching_date`, a `zone` parameter on the naming functions, and `DEFAULT_TIMEZONE` moved here from `config.py`.
- `media_server/rename_candidates.py`, `media_server/server.py`: pass the configured time zone.
- `README.md` and the `get_rename_candidates` description.
- `tests/test_normalization.py`.
- No change to the MCP tool signatures, configuration keys or the index.
