from pathlib import Path

import pytest

from media_server.errors import MediaConfigurationError
from media_server.index import FileMetadata, IndexDiagnostic, IndexView


def metadata(path: str, size: int = 1) -> FileMetadata:
    return FileMetadata(Path(path).name, path, size, "2026-01-01T00:00:00+00:00")


def test_new_root_is_scanning_unverified_and_empty() -> None:
    view = IndexView(["family"])
    assert view.status("family") == {
        "root_id": "family", "record_count": 0, "revision": 0, "state": "scanning", "verified": False,
        "live_notifications": False, "last_successful_reconciliation_at": None, "errors": [],
    }
    with pytest.raises(MediaConfigurationError, match="Unknown media root"):
        view.status("other")


def test_revision_changes_only_with_content() -> None:
    view = IndexView(["family"])
    view.publish("family", (metadata("a"),))
    assert view.status("family")["revision"] == 1
    view.publish("family", (metadata("a"),))
    view.publish("family", removed=("missing",))
    assert view.status("family")["revision"] == 1
    view.publish("family", (metadata("a", 2),))
    assert view.status("family")["revision"] == 2
    view.publish("family", (metadata("b"),), ("a",))
    assert view.status("family")["revision"] == 3
    assert view.paths("family") == ["b"]


def test_prefix_snapshots_include_only_descendants() -> None:
    view = IndexView(["family"])
    names = ["a", "a/b", "a/b/c", "a/b/d/e", "a/b-c", "a/b0", "a/bc", "z"]
    view.publish("family", tuple(metadata(name) for name in names))
    assert view.paths("family") == sorted(names)
    assert view.paths("family", "a/b") == ["a/b/c", "a/b/d/e"]
    assert view.paths("family", "a") == ["a/b", "a/b-c", "a/b/c", "a/b/d/e", "a/b0", "a/bc"]
    assert view.has_descendants("family", "a/b")
    assert not view.has_descendants("family", "a/b/c")
    snapshot = view.paths("family")
    view.publish("family", removed=("z",))
    assert "z" in snapshot


def test_coherent_pages_and_status_states() -> None:
    view = IndexView(["family"])
    view.publish("family", (metadata("z"), metadata("a")))
    first = view.page("family", 0, 1)
    assert first["state"] == "scanning"
    assert first["verified"] is False
    assert first["total_count"] == first["record_count"] == 2
    assert first["records"] == [{"filename": "a", "relative_path": "a", "size_bytes": 1, "modified_at": "2026-01-01T00:00:00+00:00"}]
    assert view.page("family", 10)["records"] == []
    for offset, limit in [(-1, 1), (True, 1), (0, 0), (0, 1001), (0, False)]:
        with pytest.raises(MediaConfigurationError):
            view.page("family", offset, limit)
    failure = IndexDiagnostic("family", "nested", "mutation_failed", "Indexing failed.")
    view.activity("family", "error", errors=(failure,))
    view.activity("family", "scanning")
    view.activity("family", "degraded")
    assert view.status("family")["state"] == "error"
    assert view.status("family")["errors"][0]["code"] == "mutation_failed"
    view.activity("family", "ready", verified=True, timestamp="recovered")
    status = view.status("family")
    assert (status["state"], status["verified"], status["errors"]) == ("ready", True, [])
    assert status["last_successful_reconciliation_at"] == "recovered"
    view.activity("family", "degraded")
    assert view.status("family")["last_successful_reconciliation_at"] == "recovered"


def test_notification_state_survives_pass_transitions() -> None:
    view = IndexView(["family"])
    unavailable = IndexDiagnostic("family", ".", "notifications_unavailable", "Live change notifications are unavailable.")
    view.notifications("family", False, unavailable)
    view.activity("family", "ready", verified=True, timestamp="now")
    status = view.status("family")
    assert status["live_notifications"] is False
    assert status["verified"] is True
    assert [error["code"] for error in status["errors"]] == ["notifications_unavailable"]
    view.notifications("family", True)
    assert view.notifications_active("family")
    assert view.status("family")["errors"] == []
    assert view.page("family")["live_notifications"] is True
