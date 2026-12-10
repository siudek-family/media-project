"""Drive the media MCP server over stdio from a sandboxed package copy.

usage: python drive.py <pkg_dir> happy|startup
"""
import asyncio
import json
import struct
import subprocess
import sys
import time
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


def image_files(stats: dict) -> int | None:
    return stats.get("by_kind", {}).get("image", {}).get("files")


async def happy(pkg: Path, sb: Path) -> None:
    media = sb / "media"
    for d in ["alpha/sub", "zeta", "2020/05/event", "2003/08/event"]:
        (media / d).mkdir(parents=True, exist_ok=True)
    (sb / "catalog").mkdir(exist_ok=True)
    (media / "alpha/photo.jpg").write_bytes(b"image-data")
    (media / "zeta/clip.mp4").write_bytes(b"video")
    # rename candidates: one to name, one misplaced, one already normalized, one without a date
    dated_png(media / "2020/05/IMG_1.PNG", "2020:05:12 14:30:15")
    dated_png(media / "2020/05/IMG_2.png", "2019:03:02 10:00:00")
    dated_png(media / "2020/05/20200501-000000.done.png", "2020:05:01 00:00:00")
    dated_png(media / "2020/05/nodate.png", None)
    # naming rules: a format fix, an event-folder file from the next month, a file in the reserved year zone
    dated_png(media / "2020/05/20200502-000000.to do.PNG", None)
    dated_png(media / "2020/05/event/IMG 3.png", "2020:06:01 09:00:00")
    dated_png(media / "2020/IMG_0.png", "2020:01:01 00:00:00")
    write_config(pkg, {"media_root": str(media), "catalog_root": str(sb / "catalog"), "index": index_settings(pkg)})
    params = StdioServerParameters(command=PY, args=["-c", LAUNCH], cwd=str(pkg))
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            print("[tools]", sorted(tool.name for tool in (await session.list_tools()).tools))
            await call(session, "get_media_stats")
            await call(session, "get_file_info", relative_path="alpha/photo.jpg")
            await call(session, "compute_checksum", relative_path="alpha/photo.jpg")
            await call(session, "create_inventory")
            print("[catalog]", sorted(path.relative_to(sb / "catalog").as_posix() for path in (sb / "catalog").rglob("*.json")))
            await call(session, "rename_media_file", source_path="alpha/photo.jpg", destination_path="alpha/renamed.jpg")
            await call(session, "move_media_file", source_path="alpha/renamed.jpg", destination_folder="2003/09")
            await call(session, "move_media_file", source_path="alpha/renamed.jpg", destination_folder="alpha/sub")
            await call(session, "move_media_file", source_path="2020/05/event/IMG 3.png", destination_folder="2003/08")
            await call(session, "move_media_file", source_path="alpha/renamed.jpg", destination_folder="2003/08")
            for _ in range(50):
                status = json.loads((await session.call_tool("get_media_index_status", {})).content[0].text)
                if ready(status):
                    break
                await asyncio.sleep(0.1)
            await call(session, "get_media_index_status")
            await call(session, "get_media_stats")
            # external change: a light pass must find a new file
            before = json.loads((await session.call_tool("get_media_stats", {})).content[0].text)
            (media / "alpha/sub/external.jpg").write_bytes(b"live")
            started = time.monotonic()
            for _ in range(100):
                stats = json.loads((await session.call_tool("get_media_stats", {})).content[0].text)
                if image_files(stats) == image_files(before) + 1:
                    break
                await asyncio.sleep(0.1)
            print(f"[external probe] found={image_files(stats) == image_files(before) + 1} "
                  f"seconds={time.monotonic() - started:.1f} full_pass_ran={full_pass_ran(before, stats)}")
            await call(session, "get_media_stats")
            # rename candidates: wait for the first computation after the verified pass
            for _ in range(100):
                text = (await session.call_tool("get_rename_candidates", {})).content[0].text
                if json.loads(text).get("current"):
                    break
                await asyncio.sleep(0.1)
            await call(session, "get_rename_candidates")
            # refused: wrong date, free-form name, reserved zone
            await call(session, "rename_media_file", source_path="2020/05/IMG_1.PNG", destination_path="2020/05/20200512-120000.IMG_1.png")
            await call(session, "rename_media_file", source_path="2020/05/IMG_1.PNG", destination_path="2020/05/holiday.png")
            await call(session, "rename_media_file", source_path="2020/IMG_0.png", destination_path="2020/20200101-000000.IMG_0.png")
            # accepted: the proposal, the event-folder proposal and the format fix
            await call(session, "rename_media_file", source_path="2020/05/IMG_1.PNG", destination_path="2020/05/20200512-143015.IMG_1.png")
            await call(
                session,
                "rename_media_file",
                source_path="2020/05/event/IMG 3.png",
                destination_path="2020/05/event/20200601-090000.IMG_3.png",
            )
            await call(
                session,
                "rename_media_file",
                source_path="2020/05/20200502-000000.to do.PNG",
                destination_path="2020/05/20200502-000000.to_do.png",
            )
            for _ in range(100):
                candidates = json.loads((await session.call_tool("get_rename_candidates", {})).content[0].text)
                if candidates.get("current") and not candidates.get("rename_candidates") and not candidates.get("format_fixes"):
                    break
                await asyncio.sleep(0.1)
            await call(session, "get_rename_candidates")
            # probes: a stray root identifier is ignored, the former listing tool is gone, paths stay confined
            await call(session, "get_media_stats", root_id="nope")
            await call(session, "get_rename_candidates", root_id="nope")
            await call(session, "list_configured_roots")
            await call(session, "get_file_info", relative_path="../catalog/alpha/photo.jpg.json")
            await call(session, "move_media_file", source_path="2003/08/renamed.jpg", destination_folder="/etc")
            # remove a folder, then the whole root, while the server runs
            (media / "zeta/clip.mp4").unlink()
            (media / "zeta").rmdir()
            await call(session, "get_file_info", relative_path="zeta/clip.mp4")
            media.rename(sb / "media-gone")
            await call(session, "get_file_info", relative_path="2003/08/renamed.jpg")
            await call(session, "get_media_stats")
            (sb / "media-gone").rename(media)


def startup(pkg: Path, sb: Path) -> None:
    (sb / "ok").mkdir(parents=True, exist_ok=True)
    (sb / "cat").mkdir(exist_ok=True)
    (sb / "afile").write_text("x")
    if not (sb / "link").exists():
        (sb / "link").symlink_to(sb / "ok", target_is_directory=True)
    cat = str(sb / "cat")
    ok = str(sb / "ok")
    cases = {
        "former-media-roots": {"media_roots": {"family": ok}, "catalog_root": cat},
        "root-is-object": {"media_root": {"family": ok}, "catalog_root": cat},
        "root-is-list": {"media_root": [ok], "catalog_root": cat},
        "root-not-string": {"media_root": 42, "catalog_root": cat},
        "root-empty": {"media_root": "", "catalog_root": cat},
        "relative-root": {"media_root": "media", "catalog_root": cat},
        "missing-root": {"media_root": str(sb / "missing"), "catalog_root": cat},
        "file-root": {"media_root": str(sb / "afile"), "catalog_root": cat},
        "symlink-root": {"media_root": str(sb / "link"), "catalog_root": cat},
        "catalog-in-root": {"media_root": str(sb), "catalog_root": cat},
        "unknown-index-key": {"media_root": ok, "catalog_root": cat, "index": {"database_path": str(sb / "state/db.sqlite3")}},
        "bad-interval": {"media_root": ok, "catalog_root": cat, "index": {"reconcile_interval_seconds": 0}},
        "bad-light-interval": {"media_root": ok, "catalog_root": cat, "index": {"light_pass_interval_seconds": 0}},
        "bad-timezone": {"media_root": ok, "catalog_root": cat, "timezone": "Mars/Olympus"},
    }
    for name, data in cases.items():
        write_config(pkg, data)
        proc = subprocess.run([PY, "-c", LAUNCH], cwd=pkg, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20)
        err = [line for line in proc.stderr.splitlines() if not line.startswith("[server module]")]
        print(f"{name:22} exit={proc.returncode} {' | '.join(err)[-300:]}")


if __name__ == "__main__":
    pkg = Path(sys.argv[1]).resolve()
    sb = pkg.parent / ("sb-" + sys.argv[2])
    sb.mkdir(exist_ok=True)
    if sys.argv[2] == "happy":
        asyncio.run(happy(pkg, sb))
    else:
        startup(pkg, sb)
