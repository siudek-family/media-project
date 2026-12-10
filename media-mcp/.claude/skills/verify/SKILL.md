---
name: verify
description: Run the media MCP server from the working tree in a sandbox and drive its tools over stdio, comparing against HEAD.
---

# Verify media-mcp at its MCP surface

The server always reads `config.json` next to the `media_server` package, and the real one points at the live library. Never edit it. Run a sandboxed copy instead.

```bash
S=<scratch dir>; P=/workspaces/media-project/media-mcp/.venv/bin/python
cd /workspaces/media-project/media-mcp
mkdir -p $S/new/pkg $S/old/pkg
cp -r media_server $S/new/pkg/ && rm -rf $S/new/pkg/media_server/__pycache__
git archive HEAD media_server | tar -x -C $S/old/pkg      # baseline
cp .claude/skills/verify/drive.py $S/
cd $S
$P drive.py new/pkg happy     # starts main() over stdio, calls every tool + probes
$P drive.py new/pkg startup   # bad configs -> stderr + exit code per case
```

Run the same against `old/pkg` and diff (normalize timestamps and the `new`/`old` path segment) to prove "no behaviour change" refactors.

Gotchas:
- The server serves one `media_root`. `happy` builds a single sandbox root: the dated `2020/...` tree at its top level and the other files in `alpha/` and `zeta/`; tools are called without `root_id`, plus probes showing that a stray `root_id` is ignored and that `list_configured_roots` is an unknown tool. A baseline from before the single root (`media_roots`) rejects this configuration and differs in every tool signature, response (`root_id` fields) and startup case, and its catalog records sat under `catalog/<root id>/`, so diffing against it is meaningless: compare against a baseline that already has `media_root`, or check the new output on its own.
- `drive.py` launches with `python -c` and `cwd=<pkg>` so the sandbox copy shadows the editable install. Check the `[server module]` stderr line.
- The `media-files` MCP server attached to Claude Code runs the built container image, not the working tree, so it can't verify uncommitted changes.
- The index is memory-only, so nothing is written beside `config.json`. `happy` uses a 3600-second `reconcile_interval_seconds` and a 2-second `light_pass_interval_seconds`, so the `sub/external.jpg` probe passes through a light pass; its `[external probe]` line prints how long that took and `full_pass_ran=False` when `verified_at` did not move. A baseline without light passes rejects that key, so `drive.py` gives it a 5-second full pass interval instead and its probe reports `full_pass_ran=True`. Baselines before the state object report `state` as a string with `verified` and `last_successful_reconciliation_at`, name only `reconcile_interval_seconds` in the `unknown-index-key` error and fail `bad-light-interval` as an unknown key, so expect those diffs. Normalize the log-line clock as well as ISO timestamps when diffing. Against a pre-in-memory baseline, `index.database_path` (the `unknown-index-key` case) is still accepted, so expect that diff. Baselines that still had change notifications report a `live_notifications` field in status and stats and used a `sub/live.jpg` probe, so expect those diffs too.
- `happy` also drives `get_rename_candidates` on the dated `2020/` tree whose PNGs get EXIF dates from `exiftool`, so exiftool must be on `PATH`. Baselines from before rename candidates have no such tool and no `timezone` key (the `bad-timezone` case starts there), so expect those diffs.
- `happy` also exercises the naming rules of `rename_media_file`: a wrong-date rename, a free-form name and a rename in the reserved `2020/` year zone must be refused, while the proposal, an event-folder proposal (`2020/05/event/`) and a format fix succeed. Baselines from before these rules accept the refused renames (so later lines differ) and return no `format_fixes` fields.
- `happy` moves files with `destination_folder`: a missing month folder, a folder outside `yyyy/MM` and an event file sent to another level are refused, and `alpha/renamed.jpg` goes to `2003/08`. Baselines from before this rule take `destination_path` and reject every move call, so later lines differ.
