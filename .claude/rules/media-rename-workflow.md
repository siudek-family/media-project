# Media rename workflow

## Conversation

- Talk to the user in Polish. Code, commits, OpenSpec files and this file stay in English.
- Treat the user's email, names and phone numbers (including those in call-recording file names) as private. In tests, specs, commit messages and PR text use made-up contacts such as "Jan Kowalski (123 456 789)". Real names appear only in the conversation.

## Target name format

- `yyyyMMdd-HHmmss[-N].<stem>.<lower ext>`. The server proposes the name in `get_rename_candidates`; `rename_media_file` accepts only the server's own proposal for a source, so never try to work around a refusal. Give the user an `mv -n` line instead.
- Non-ASCII names may be stored decomposed (for example "Ż" as `Z` + U+0307). If a path fails with "not a regular file", inspect the bytes with `od -c` and use the original form.

## Main loop

1. Wait until `get_media_index_status` is `ready` (poll with `sleep 20`–`29`, never one long sleep; a scan after a server rebuild takes about 60–80 s). Entries can be applied even when `current` is false, and a stale "incomplete" error for an old path of an already renamed file is harmless.
2. Call `get_rename_candidates` (it returns at most 100 entries).
3. Apply every clear proposal with `rename_media_file`, in parallel batches of up to about 100, in the order given by the server.
4. Hold doubtful files. Send one short Polish progress line between batches and name the held files.
5. When 30 or more held files have accumulated, stop applying and present the decisions. The user may change this threshold ("do decyzji 50+").
6. Repeat until the user interrupts.

## What is clear (apply without asking)

- A time confirmed by `ExifIFD:DateTimeOriginal` or by `QuickTime:CreateDate - QuickTime:Duration`, also with the "at UTC+00:00" note for camera files.
- A name that is a few seconds (up to about 10 s) off the EXIF time: apply the server proposal. Cleanup of such differences happens later, in a separate process.
- App-name stems (`.Maps`, `.DuckDuckGo`, `.Facebook`, `.Zepp_Life`, and so on), `(0)` counters that become `.0`, camera counters such as `_001` that become `.001`.
- Two different photos in the same second where the later one gets `-1`.
- Later-saved copies (a later `yyyyMMdd_HHmmss` stem) and `IMG_`/`VID_` copy markers: the server handles them, so apply.
- `(phone)` and `(mic)` recordings with confirmed times, and call recordings.
- A different, later date left in the stem is accepted.
- Silent videos (no audio track) whose name time is 12–163 s before the QuickTime end are treated as sped-up: the name time is the true start and the fix is XMP (see below).
- Videos with an audio track that are not time-lapse: accept the server proposal (end time plus the name in the stem).
- Duplicates: rename the original or base file first, then the copy gets `-1`. Never propose deleting a duplicate.

## What to hold for a decision

- A bare `QuickTime:CreateDate` source (time not confirmed by the duration).
- A proposed name that repeats the date in the stem: flag it and suggest a rule change.
- A pair of different files where the server gives `-1` to the original instead of the copy (for example `X.jpg` and `X (2).jpg`).
- Any proposal that moves a file (moves always need approval), changes the date by more than a few seconds, or needs an algorithm change.
- Anything the rules above do not cover.

## Presenting decisions

- The user cannot see earlier messages. Make each decision self-contained and give the full path of every file.
- One decision per message, with a recommendation.
- End with the question in its own final paragraph, naming the action and its target in plain words.
- If the user must change a file by hand, say which file and give dry-run `mv -n` lines or exiftool commands for WSL. The library path in WSL is `/mnt/x/OneDrive/Osobiste/Media/source/Rodzinne`.

## Fixing wrong video dates

- Only add `XMP-photoshop:DateCreated`. Never change existing tags and never add `Keys:CreationDate`. XMP `DateCreated` outranks `CreateDate`.
- Ordinary case: ISO time with the zone. QuickTime `CreateDate` is UTC; Poland is +01:00 (CET) or +02:00 (CEST).
- Trip videos shot in another zone (for example Cyprus, UTC+3): write the time without a zone so that the name keeps trip-local time. The server converts XMP values that carry an offset to the configured Warsaw zone.

## Library and safety

- The library is mounted read-only at `/mnt/media-ro/source/Rodzinne` in the dev container. `exiftool`, `ls`, `find` and `md5sum` are allowed. Changes go only through the MCP tools.
- Never delete library files and never ask to. The user may remove files himself.
- Before applying renames under a new rule, save an old→new TSV in `rename-log/` (gitignored, columns old and new).
- Verify claims about standards or programs on the web and link the sources.

## Changing the server rules

- Rule changes are OpenSpec changes in `media-mcp/openspec/changes/<name>/`, with code in `media-mcp/media_server/normalization.py`, tests in `media-mcp/tests/` and the README table updated.
- Checks to run in `media-mcp`: `uv run ruff check media_server tests`, `uv run ruff format --check`, `uv run mypy`, `uv run pytest -q`, `openspec validate`, and `find_format_fixes` over the library paths (expected 0).
- Branch first and never commit on main. "commit" means commit only; push only when asked. Never touch or commit `.devcontainer/devcontainer-lock.json`.
- `gh` is not logged in. After a push give the user the compare URL `https://github.com/siudek-family/media-project/compare/main...<branch>` and the PR text; the user opens the PR and merges himself.
- The user rebuilds the server with `docker compose up -d --build media-mcp` in `.devcontainer` and then says "done". Do not stop processes you did not start.
