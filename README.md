# Media Project

Media-library operations exposed exclusively through local MCP servers.

| Path | Contents |
| --- | --- |
| [`media-mcp/`](media-mcp/README.md) | Media MCP server: `media_server` package, tests, OpenSpec artifacts, Dockerfile |
| `.devcontainer/` | Three-container dev environment (`dev`, `media-mcp` and `telemetry`, the live telemetry dashboard) |
| `.mcp.json` | Claude Code client configuration pointing at `http://media-mcp:8000/mcp` |
