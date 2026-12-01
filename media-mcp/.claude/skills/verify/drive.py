"""Drive the media MCP server over stdio from a sandboxed package copy.

usage: python drive.py <pkg_dir> happy|startup
"""
import asyncio
import json
import subprocess
import sys
from pathlib import Path

from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

PY = "/workspaces/media-project/media-mcp/.venv/bin/python"
LAUNCH = "import sys, media_server.server as s; print('[server module]', s.__file__, file=sys.stderr); s.main()"


def write_config(pkg: Path, data: object) -> None:
    (pkg / "media_server" / "config.json").write_text(json.dumps(data), encoding="utf-8")


async def call(session: ClientSession, name: str, **args: object) -> str:
    result = await session.call_tool(name, args)
    text = " ".join(getattr(c, "text", "") for c in result.content)
    tag = "ERROR" if result.is_error else "ok"
    print(f"> {name}({', '.join(f'{k}={v!r}' for k, v in args.items())}) [{tag}]\n  {text}")
    return text


async def happy(pkg: Path, sb: Path) -> None:
    for d in ["media/alpha/sub", "media/zeta", "catalog"]:
        (sb / d).mkdir(parents=True, exist_ok=True)
    (sb / "media/alpha/photo.jpg").write_bytes(b"image-data")
    (sb / "media/zeta/clip.mp4").write_bytes(b"video")
    write_config(pkg, {
        # zeta first on purpose: listing must still be sorted
        "media_roots": {"zeta": str(sb / "media/zeta"), "alpha": str(sb / "media/alpha")},
        "catalog_root": str(sb / "catalog"),
        # A long interval: after the first pass, index changes can only come from live notifications.
        "index": {"reconcile_interval_seconds": 3600},
    })
    params = StdioServerParameters(command=PY, args=["-c", LAUNCH], cwd=str(pkg))
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            await call(session, "list_configured_roots")
            await call(session, "get_media_stats", root_id="alpha")
            await call(session, "get_file_info", root_id="alpha", relative_path="photo.jpg")
            await call(session, "compute_checksum", root_id="alpha", relative_path="photo.jpg")
            await call(session, "create_inventory", root_id="alpha")
            await call(session, "rename_media_file", root_id="alpha", source_path="photo.jpg", destination_path="renamed.jpg")
            await call(session, "move_media_file", root_id="alpha", source_path="renamed.jpg", destination_path="sub/renamed.jpg")
            for _ in range(50):
                status = json.loads((await session.call_tool("get_media_index_status", {"root_id": "alpha"})).content[0].text)
                if status.get("state") == "ready" and status.get("verified"):
                    break
                await asyncio.sleep(0.1)
            await call(session, "get_media_index_status", root_id="alpha")
            await call(session, "get_media_stats", root_id="alpha")
            await call(session, "get_media_stats", root_id="zeta")
            # live notification: an external file must appear without a reconciliation pass
            (sb / "media/alpha/sub/live.jpg").write_bytes(b"live")
            for _ in range(50):
                stats = json.loads((await session.call_tool("get_media_stats", {"root_id": "alpha"})).content[0].text)
                if stats.get("by_kind", {}).get("image", {}).get("files") == 2:
                    break
                await asyncio.sleep(0.1)
            await call(session, "get_media_stats", root_id="alpha")
            # probes
            await call(session, "get_media_stats", root_id="nope")
            await call(session, "get_file_info", root_id="alpha", relative_path="../zeta/clip.mp4")
            await call(session, "move_media_file", root_id="alpha", source_path="sub/renamed.jpg", destination_path="/etc/x.jpg")
            # remove a root directory while the server runs
            (sb / "media/zeta/clip.mp4").unlink()
            (sb / "media/zeta").rmdir()
            await call(session, "get_media_stats", root_id="zeta")
            await call(session, "get_file_info", root_id="zeta", relative_path="clip.mp4")
            await call(session, "list_configured_roots")


def startup(pkg: Path, sb: Path) -> None:
    (sb / "ok").mkdir(parents=True, exist_ok=True)
    (sb / "cat").mkdir(exist_ok=True)
    (sb / "afile").write_text("x")
    if not (sb / "link").exists():
        (sb / "link").symlink_to(sb / "ok", target_is_directory=True)
    cat = str(sb / "cat")
    cases = {
        "roots-is-list": {"media_roots": [], "catalog_root": cat},
        "roots-empty": {"media_roots": {}, "catalog_root": cat},
        "empty-id": {"media_roots": {"": str(sb / "ok")}, "catalog_root": cat},
        "path-not-string": {"media_roots": {"family": 42}, "catalog_root": cat},
        "relative-root": {"media_roots": {"family": "media"}, "catalog_root": cat},
        "missing-root": {"media_roots": {"family": str(sb / "missing")}, "catalog_root": cat},
        "file-root": {"media_roots": {"family": str(sb / "afile")}, "catalog_root": cat},
        "symlink-root": {"media_roots": {"family": str(sb / "link")}, "catalog_root": cat},
        "2nd-root-missing": {"media_roots": {"a": str(sb / "ok"), "b": str(sb / "missing")}, "catalog_root": cat},
        "catalog-in-root": {"media_roots": {"family": str(sb)}, "catalog_root": cat},
        "unknown-index-key": {"media_roots": {"family": str(sb / "ok")}, "catalog_root": cat,
                              "index": {"database_path": str(sb / "state/db.sqlite3")}},
        "bad-interval": {"media_roots": {"family": str(sb / "ok")}, "catalog_root": cat,
                         "index": {"reconcile_interval_seconds": 0}},
    }
    for name, data in cases.items():
        write_config(pkg, data)
        proc = subprocess.run([PY, "-c", LAUNCH], cwd=pkg, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=20)
        err = [l for l in proc.stderr.splitlines() if not l.startswith("[server module]")]
        print(f"{name:22} exit={proc.returncode} {' | '.join(err)[-300:]}")


if __name__ == "__main__":
    pkg = Path(sys.argv[1]).resolve()
    sb = pkg.parent / ("sb-" + sys.argv[2])
    sb.mkdir(exist_ok=True)
    if sys.argv[2] == "happy":
        asyncio.run(happy(pkg, sb))
    else:
        startup(pkg, sb)
