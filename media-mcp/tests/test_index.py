import random
from pathlib import Path

import pytest

from media_server.errors import MediaConfigurationError
from media_server.index import FileMetadata, IndexDiagnostic, IndexView
from media_server.media_kinds import extension_of, kind_of


def metadata(path: str, size: int = 1) -> FileMetadata:
    return FileMetadata(Path(path).name, path, size, "2026-01-01T00:00:00+00:00")


def extension_counts(view: IndexView, root_id: str = "family") -> dict[str, tuple[int, int]]:
    return {item["extension"]: (item["files"], item["bytes"]) for item in view.stats(root_id)["by_extension"]}


def test_new_root_is_scanning_unverified_and_empty() -> None:
    view = IndexView(["family"])
    assert view.status("family") == {
        "root_id": "family",
        "record_count": 0,
        "revision": 0,
        "state": "scanning",
        "verified": False,
        "live_notifications": False,
        "last_successful_reconciliation_at": None,
        "errors": [],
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


def test_record_accessor_and_status_states() -> None:
    view = IndexView(["family"])
    view.publish("family", (metadata("z"), metadata("a")))
    assert view.record("family", "a") == metadata("a")
    assert view.record("family", "missing") is None
    with pytest.raises(MediaConfigurationError, match="Unknown media root"):
        view.record("other", "a")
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


def test_pass_after_success_is_reconciling_and_stays_verified() -> None:
    view = IndexView(["family"])
    view.begin_pass("family")
    status = view.status("family")
    assert (status["state"], status["verified"], status["last_successful_reconciliation_at"]) == ("scanning", False, None)
    view.activity("family", "ready", verified=True, timestamp="first")
    view.begin_pass("family")
    status = view.status("family")
    assert (status["state"], status["verified"], status["last_successful_reconciliation_at"]) == ("reconciling", True, "first")
    view.activity("family", "ready", verified=True, timestamp="second")
    status = view.status("family")
    assert (status["state"], status["verified"], status["last_successful_reconciliation_at"]) == ("ready", True, "second")


def test_reconciling_pass_that_does_not_succeed_drops_verification() -> None:
    view = IndexView(["family"])
    view.activity("family", "ready", verified=True, timestamp="first")
    view.begin_pass("family")
    rejected = IndexDiagnostic("family", "nested", "access_denied", "Directory could not be enumerated.")
    view.activity("family", "degraded", errors=(rejected,))
    status = view.status("family")
    assert (status["state"], status["verified"], status["last_successful_reconciliation_at"]) == ("degraded", False, "first")
    view.begin_pass("family")
    status = view.status("family")
    assert (status["state"], status["verified"], status["errors"]) == ("scanning", False, [])
    assert status["last_successful_reconciliation_at"] == "first"


def test_pass_in_error_state_keeps_the_error() -> None:
    view = IndexView(["family"])
    view.activity("family", "ready", verified=True, timestamp="first")
    failure = IndexDiagnostic("family", "nested", "mutation_failed", "Indexing failed.")
    view.activity("family", "error", errors=(failure,))
    view.begin_pass("family")
    status = view.status("family")
    assert (status["state"], status["verified"], status["last_successful_reconciliation_at"]) == ("error", False, "first")
    assert [error["code"] for error in status["errors"]] == ["mutation_failed"]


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
    assert view.stats("family")["live_notifications"] is True


def test_extension_totals_follow_add_resize_rename_and_removal() -> None:
    view = IndexView(["family"])
    view.publish("family", (metadata("a/one.JPG", 10), metadata("two.jpg", 20)))
    assert extension_counts(view) == {".jpg": (2, 30)}
    view.publish("family", (metadata("two.jpg", 25),))
    assert extension_counts(view) == {".jpg": (2, 35)}
    view.publish("family", (metadata("two.mp4", 25),), ("two.jpg",))
    assert extension_counts(view) == {".jpg": (1, 10), ".mp4": (1, 25)}
    view.publish("family", removed=("a/one.JPG",))
    assert extension_counts(view) == {".mp4": (1, 25)}
    view.publish("family", removed=("two.mp4",))
    assert view.stats("family")["by_extension"] == []


def test_stats_of_a_verified_root() -> None:
    view = IndexView(["family"])
    view.publish("family", (metadata("a.jpg", 10), metadata("b.jpg", 20), metadata("c.mp4", 100), metadata("d.json", 5)))
    view.activity("family", "ready", verified=True, timestamp="now")
    stats = view.stats("family")
    assert stats == {
        **view.status("family"),
        "total": {"files": 4, "bytes": 135},
        "media": {"files": 3, "bytes": 130},
        "by_kind": {
            "image": {"files": 2, "bytes": 30},
            "video": {"files": 1, "bytes": 100},
            "audio": {"files": 0, "bytes": 0},
            "other": {"files": 1, "bytes": 5},
        },
        "by_extension": [
            {"extension": ".jpg", "kind": "image", "files": 2, "bytes": 30},
            {"extension": ".json", "kind": "other", "files": 1, "bytes": 5},
            {"extension": ".mp4", "kind": "video", "files": 1, "bytes": 100},
        ],
        "other_extensions": {"extensions": 0, "files": 0, "bytes": 0},
    }
    assert (stats["state"], stats["verified"]) == ("ready", True)


def test_stats_while_scanning_and_for_unknown_root() -> None:
    view = IndexView(["family"])
    empty = view.stats("family")
    assert (empty["state"], empty["verified"], empty["last_successful_reconciliation_at"]) == ("scanning", False, None)
    assert empty["total"] == {"files": 0, "bytes": 0}
    assert all(totals == {"files": 0, "bytes": 0} for totals in empty["by_kind"].values())
    view.publish("family", (metadata("README", 3), metadata(".DS_Store", 4)))
    partial = view.stats("family")
    assert (partial["state"], partial["verified"], partial["record_count"]) == ("scanning", False, 2)
    assert partial["by_extension"] == [{"extension": "", "kind": "other", "files": 2, "bytes": 7}]
    assert partial["media"] == {"files": 0, "bytes": 0}
    with pytest.raises(MediaConfigurationError, match="Unknown media root"):
        view.stats("other")


def test_per_extension_breakdown_is_capped_with_a_remainder() -> None:
    view = IndexView(["family"])
    # Extension .e00 has 60 files, .e01 has 59, ... .e59 has 1, so the order is fully determined by file count.
    view.publish("family", tuple(metadata(f"{n}-{i}.e{n:02d}", 2) for n in range(60) for i in range(60 - n)))
    stats = view.stats("family")
    assert [item["extension"] for item in stats["by_extension"]] == [f".e{n:02d}" for n in range(50)]
    rest = sum(60 - n for n in range(50, 60))
    assert stats["other_extensions"] == {"extensions": 10, "files": rest, "bytes": 2 * rest}
    assert stats["total"]["files"] == sum(range(1, 61))


def test_ties_are_ordered_by_extension() -> None:
    view = IndexView(["family"])
    view.publish("family", (metadata("b.png"), metadata("a.gif"), metadata("c")))
    assert [item["extension"] for item in view.stats("family")["by_extension"]] == ["", ".gif", ".png"]


def test_stats_match_recomputation_after_random_changes() -> None:
    generator = random.Random(20261201)
    names = [f"d{d}/f{f}{extension}" for d in range(3) for f in range(5) for extension in (".jpg", ".MOV", ".mp3", ".txt", "")]
    view = IndexView(["family"])
    for _ in range(500):
        if generator.random() < 0.6:
            batch = tuple(metadata(generator.choice(names), generator.randrange(1000)) for _ in range(generator.randrange(1, 4)))
            view.publish("family", batch)
        else:
            view.publish("family", removed=tuple(generator.sample(names, generator.randrange(1, 4))))
        expected: dict[str, list[int]] = {}
        for path in view.paths("family"):
            record = view.record("family", path)
            assert record is not None
            totals = expected.setdefault(extension_of(record.filename), [0, 0])
            totals[0] += 1
            totals[1] += record.size_bytes
        stats = view.stats("family")
        assert extension_counts(view) == {extension: (files, size) for extension, (files, size) in expected.items()}
        assert stats["total"] == {"files": len(view.paths("family")), "bytes": sum(size for _, size in expected.values())}
        for kind, totals in stats["by_kind"].items():
            matching = [value for extension, value in expected.items() if kind_of(extension) == kind]
            assert totals == {"files": sum(v[0] for v in matching), "bytes": sum(v[1] for v in matching)}
