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
- `drive.py` launches with `python -c` and `cwd=<pkg>` so the sandbox copy shadows the editable install. Check the `[server module]` stderr line.
- The `media-files` MCP server attached to Claude Code runs the built container image, not the working tree, so it can't verify uncommitted changes.
- Set `index.database_path` and a short `reconcile_interval_seconds` in the sandbox config. Otherwise index state lands beside `config.json`.
- Some files use CRLF (`filesystem.py`, `tests/test_filesystem.py`). Edit them byte-safely.
