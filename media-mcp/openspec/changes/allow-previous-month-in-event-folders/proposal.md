# Proposal

## Why

A trip or party filed under one month may start in the month before: the holiday in `2022/09/Turcja` begins on 31 August, so its first day is reported as misplaced and gets no date-based names.

## What Changes

- A file in an event folder may be from the month before its `yyyy/MM` folder, in addition to that month and the following one. January folders accept December of the previous year.
- The `allowed_months` of a misplaced event-folder entry lists three months instead of two.
- Files directly in `yyyy/MM` still accept only their own month.

## Capabilities

### New Capabilities

### Modified Capabilities

- `media-filename-normalization`: an event folder has three allowed capture months

## Impact

`media_server/normalization.py` (allowed months), its tests, and the README description of the dated library. Files of a previous month that are now misplaced in event folders become rename candidates, and their date prefixes are accepted.
