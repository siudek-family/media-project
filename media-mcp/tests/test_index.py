import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from media_server.index import FileMetadata, IndexDelta, IndexDiagnostic, IndexStorage, IndexStorageError, IndexView


def metadata(path: str, size: int = 1) -> FileMetadata:
    return FileMetadata(Path(path).name, path, size, "2026-01-01T00:00:00+00:00")


def test_storage_reopens_and_rolls_back_failed_batch(tmp_path: Path) -> None:
    database = tmp_path / "state" / "db"
    roots = {"family": tmp_path / "media"}
    store = IndexStorage(database, roots)
    delta = store.apply("family", (metadata("a"),))
    assert delta.revision == 1
    with pytest.raises(sqlite3.IntegrityError):
        store.apply("family", (metadata("b"), metadata("bad", -1)), ("a",))
    assert store.load_batch("family", "", 100) == (metadata("a"),)
    assert store.root_state("family") == (1, None)
    store.finish_pass("family", "historical")
    store.close()
    reopened = IndexStorage(database, roots)
    assert reopened.load_batch("family", "", 100) == (metadata("a"),)
    assert reopened.root_state("family") == (1, "historical")
    reopened.close()


@pytest.mark.parametrize("kind", ["corrupt", "unsupported", "unrecognized", "broken_schema"])
def test_storage_never_resets_invalid_database(tmp_path: Path, kind: str) -> None:
    database = tmp_path / "db"
    if kind == "corrupt":
        database.write_bytes(b"not sqlite")
    else:
        connection = sqlite3.connect(database)
        connection.execute("CREATE TABLE unrelated(value)")
        if kind in ("unsupported", "broken_schema"):
            connection.execute(f"PRAGMA user_version = {99 if kind == 'unsupported' else 1}")
        connection.commit()
        connection.close()
    before = database.read_bytes()
    with pytest.raises(IndexStorageError):
        IndexStorage(database, {"family": tmp_path / "media"})
    assert database.read_bytes() == before


def test_session_ownership_across_connections_and_processes(tmp_path: Path) -> None:
    database = tmp_path / "db"
    roots = {"family": tmp_path / "media"}
    owner = IndexStorage(database, roots)
    owner.apply("family", (metadata("a"),))
    with pytest.raises(IndexStorageError, match="locked"):
        IndexStorage(database, roots, timeout=0.01)
    result = subprocess.run(
        [sys.executable, "-c",
         "from pathlib import Path; from media_server.index import IndexStorage;"
         f"IndexStorage(Path({str(database)!r}), {{'family': Path({str(roots['family'])!r})}}, timeout=0.01)"],
        capture_output=True, text=True, timeout=10,
    )
    assert result.returncode != 0
    assert "locked" in result.stderr
    owner.close()
    reopened = IndexStorage(database, roots)
    reopened.close()


def test_committed_records_survive_process_termination(tmp_path: Path) -> None:
    database = tmp_path / "db"
    root = tmp_path / "media"
    result = subprocess.run(
        [sys.executable, "-c",
         "import os; from pathlib import Path; from media_server.index import FileMetadata, IndexStorage;"
         f"s=IndexStorage(Path({str(database)!r}), {{'family': Path({str(root)!r})}});"
         "s.apply('family', (FileMetadata('a', 'a', 1, 'now'),)); os._exit(0)"],
        capture_output=True, text=True, timeout=10,
    )
    assert result.returncode == 0, result.stderr
    store = IndexStorage(database, {"family": root})
    assert store.load_batch("family", "", 100) == (FileMetadata("a", "a", 1, "now"),)
    store.close()


def test_root_invalidation_and_complete_keyset_loading(tmp_path: Path) -> None:
    database = tmp_path / "db"
    store = IndexStorage(database, {"family": tmp_path / "old", "removed": tmp_path / "removed", "keep": tmp_path / "keep"})
    for root_id in ["family", "removed", "keep"]:
        store.apply(root_id, tuple(metadata(f"nested/{number:03}") for number in range(11)))
    store.close()
    store = IndexStorage(database, {"family": tmp_path / "new", "keep": tmp_path / "keep"})
    assert store.load_batch("family", "", 100) == ()
    assert store.connection.execute("SELECT COUNT(*) FROM records WHERE root_id = 'removed'").fetchone()[0] == 0
    view = IndexView(["family", "keep"])
    after = ""
    while batch := store.load_batch("keep", after, 3):
        view.publish("keep", IndexDelta(batch))
        after = batch[-1].relative_path
    page = view.page("keep")
    assert page["total_count"] == 11
    assert [record["relative_path"] for record in page["records"]] == [f"nested/{number:03}" for number in range(11)]
    store.close()


def test_coherent_partial_pages_revisions_and_failed_publication(tmp_path: Path) -> None:
    store = IndexStorage(tmp_path / "db", {"family": tmp_path / "media"})
    view = IndexView(["family"])
    view.publish("family", store.apply("family", (metadata("z"), metadata("a"))))
    first = view.page("family", 0, 1)
    assert first["state"] == "loading"
    assert first["verified"] is False
    assert first["total_count"] == first["record_count"] == 2
    assert first["records"][0]["relative_path"] == "a"
    with pytest.raises(sqlite3.IntegrityError):
        view.publish("family", store.apply("family", (metadata("bad", -1),)))
    assert view.page("family", 0, 1) == first
    view.publish("family", store.apply("family", (metadata("a", 2),), ("z",)))
    assert view.page("family")["revision"] > first["revision"]
    assert first["total_count"] == 2
    assert view.page("family", 10)["records"] == []
    failure = IndexDiagnostic("family", ".", "persistence_failed", "Persistence failed.")
    view.activity("family", "error", errors=(failure,))
    view.activity("family", "scanning")
    view.activity("family", "degraded")
    assert view.status("family")["state"] == "error"
    assert view.status("family")["errors"][0]["code"] == "persistence_failed"
    view.activity("family", "ready", verified=True, timestamp="recovered")
    assert view.status("family")["errors"] == []
    store.close()
