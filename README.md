# Media Project

Media-library operations exposed exclusively through local MCP servers.

| Path | Contents |
| --- | --- |
| [`media-mcp/`](media-mcp/README.md) | Media MCP server: `media_server` package, tests, OpenSpec artifacts, Dockerfile |
| `.devcontainer/` | Two-container dev environment (`dev` and `media-mcp`) and its tests |
| `.mcp.json` | Claude Code client configuration pointing at `http://media-mcp:8000/mcp` |

Dev container setup tests run with the server's dev environment:

```sh
uv run --project media-mcp pytest .devcontainer/tests
```
