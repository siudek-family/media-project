"""Drive the media MCP server over stdio from a sandboxed package copy.

usage: python drive.py <pkg_dir> happy|startup
"""
import asyncio
import json
import time
import struct
import subprocess
import sys
import zlib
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


def dated_png(path: Path, date: str | None) -> None:
    """A 1x1 PNG, with EXIF DateTimeOriginal written by exiftool when date is given."""
    def chunk(kind: bytes, payload: bytes) -> bytes:
        return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", zlib.crc32(kind + payload))
    header = chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + header + chunk(b"IDAT", zlib.compress(b"\x00\x80")) + chunk(b"IEND", b""))
    if date:
        subprocess.run(["exiftool", "-q", "-q", "-overwrite_original", f"-EXIF:DateTimeOriginal={date}", str(path)], check=True)


def index_settings(pkg: Path) -> dict:
    """A long full pass interval and a short light pass interval, so the external-change probe relies on a light pass.

    A baseline without light passes rejects the light pass key; it gets a short full pass interval instead.
    """
    if "light_pass_interval_seconds" in (pkg / "media_server" / "config.py").read_text():
        return {"reconcile_interval_seconds": 3600, "light_pass_interval_seconds": 2}
    return {"reconcile_interval_seconds": 5}


def ready(status: dict) -> bool:
    """Ready and verified, in the state-object shape or the older `state` string plus `verified` flag."""
    state = status.get("state")
    if isinstance(state, dict):
        return state.get("name") == "ready"
    return state == "ready" and bool(status.get("verified"))


def full_pass_ran(before: dict, after: dict) -> bool | None:
    """Whether a full pass ended between two responses; None when the shape has no verified time."""
    if isinstance(before.get("state"), dict):
        return before["state"].get("verified_at") != after["state"].get("verified_at")
    if "last_successful_reconciliation_at" in before:
        return before["last_successful_reconciliation_at"] != after.get("last_successful_reconciliation_at")
    return None


async def happy(pkg: Path, sb: Path) -> None:
    for d in ["media/alpha/sub", "media/zeta", "media/dated/2020/05/event", "catalog"]:
        (sb / d).mkdir(parents=True, exist_ok=True)
    (sb / "media/alpha/photo.jpg").write_bytes(b"image-data")
    (sb / "media/zeta/clip.mp4").write_bytes(b"video")
    # rename candidates: one to name, one misplaced, one already normalized, one without a date
    dated_png(sb / "media/dated/2020/05/IMG_1.PNG", "2020:05:12 14:30:15")
    dated_png(sb / "media/dated/2020/05/IMG_2.png", "2019:03:02 10:00:00")
    dated_png(sb / "media/dated/2020/05/20200501-000000.done.png", "2020:05:01 00:00:00")
    dated_png(sb / "media/dated/2020/05/nodate.png", None)
    # naming rules: a format fix, an event-folder file from the next month, a file in the reserved year zone
    dated_png(sb / "media/dated/2020/05/20200502-000000.to do.PNG", None)
    dated_png(sb / "media/dated/2020/05/event/IMG 3.png", "2020:06:01 09:00:00")
    dated_png(sb / "media/dated/2020/IMG_0.png", "2020:01:01 00:00:00")
    write_config(pkg, {
        # zeta first on purpose: listing must still be sorted
        "media_roots": {"zeta": str(sb / "media/zeta"), "alpha": str(sb / "media/alpha"), "dated": str(sb / "media/dated")},
        "catalog_root": str(sb / "catalog"),
        "index": index_settings(pkg),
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
                if ready(status):
                    break
                await asyncio.sleep(0.1)
            await call(session, "get_media_index_status", root_id="alpha")
            await call(session, "get_media_stats", root_id="alpha")
            await call(session, "get_media_stats", root_id="zeta")
            # external change: a light pass (or, before light passes, the next periodic full pass) must find a new file
            before = json.loads((await session.call_tool("get_media_index_status", {"root_id": "alpha"})).content[0].text)
            (sb / "media/alpha/sub/external.jpg").write_bytes(b"live")
            started = time.monotonic()
            for _ in range(100):
                stats = json.loads((await session.call_tool("get_media_stats", {"root_id": "alpha"})).content[0].text)
                if stats.get("by_kind", {}).get("image", {}).get("files") == 2:
                    break
                await asyncio.sleep(0.1)
            print(f"[external probe] found={stats.get('by_kind', {}).get('image', {}).get('files') == 2} "
                  f"seconds={time.monotonic() - started:.1f} full_pass_ran={full_pass_ran(before, stats)}")
            await call(session, "get_media_stats", root_id="alpha")
            # rename candidates: wait for the first computation after the verified pass
            for _ in range(100):
                text = (await session.call_tool("get_rename_candidates", {"root_id": "dated"})).content[0].text
                if json.loads(text).get("current"):
                    break
                await asyncio.sleep(0.1)
            await call(session, "get_rename_candidates", root_id="dated")
            # refused: wrong date, free-form name, reserved zone
            await call(session, "rename_media_file", root_id="dated", source_path="2020/05/IMG_1.PNG",
                       destination_path="2020/05/20200512-120000.IMG_1.png")
            await call(session, "rename_media_file", root_id="dated", source_path="2020/05/IMG_1.PNG",
                       destination_path="2020/05/holiday.png")
            await call(session, "rename_media_file", root_id="dated", source_path="2020/IMG_0.png",
                       destination_path="2020/20200101-000000.IMG_0.png")
            # accepted: the proposal, the event-folder proposal and the format fix
            await call(session, "rename_media_file", root_id="dated", source_path="2020/05/IMG_1.PNG",
                       destination_path="2020/05/20200512-143015.IMG_1.png")
            await call(session, "rename_media_file", root_id="dated", source_path="2020/05/event/IMG 3.png",
                       destination_path="2020/05/event/20200601-090000.IMG_3.png")
            await call(session, "rename_media_file", root_id="dated", source_path="2020/05/20200502-000000.to do.PNG",
                       destination_path="2020/05/20200502-000000.to_do.png")
            for _ in range(100):
                candidates = json.loads((await session.call_tool("get_rename_candidates", {"root_id": "dated"})).content[0].text)
                if candidates.get("current") and not candidates.get("rename_candidates") and not candidates.get("format_fixes"):
                    break
                await asyncio.sleep(0.1)
            await call(session, "get_rename_candidates", root_id="dated")
            # probes
            await call(session, "get_rename_candidates", root_id="nope")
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
        "bad-light-interval": {"media_roots": {"family": str(sb / "ok")}, "catalog_root": cat,
                               "index": {"light_pass_interval_seconds": 0}},
        "bad-timezone": {"media_roots": {"family": str(sb / "ok")}, "catalog_root": cat, "timezone": "Mars/Olympus"},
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
