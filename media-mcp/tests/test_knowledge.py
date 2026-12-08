"""Given/when/then tests of RootKnowledge and KnowledgeBase: no threads, no clock, no filesystem."""

import random
from pathlib import Path

import pytest

from media_server.errors import MediaConfigurationError
from media_server.knowledge import (
    ERROR_LIMIT,
    AcknowledgeMutation,
    FilesObserved,
    ForgetProtections,
    KnowledgeBase,
    KnowledgeMessage,
    MutationNotIndexed,
    PassCancelled,
    PassCompleted,
    PassFailed,
    PassIncomplete,
    PassOpened,
    PassStarted,
    PathsObservedAbsent,
    ReconciliationNeeded,
    RootKnowledge,
    WorkerFailed,
)
from media_server.media_index import FileMetadata, MediaIndexDiagnostic
from media_server.media_kinds import extension_of, kind_of


def metadata(path: str, size: int = 1) -> FileMetadata:
    return FileMetadata(Path(path).name, path, size, "2026-01-01T00:00:00+00:00")


def diagnostic(code: str, path: str = ".") -> MediaIndexDiagnostic:
    return MediaIndexDiagnostic("family", path, code, f"Simulated {code}.")


def observed(*records: FileMetadata, as_of: int = 0) -> FilesObserved:
    return FilesObserved(records, as_of)


def absent(*paths: str, as_of: int = 0) -> PathsObservedAbsent:
    return PathsObservedAbsent(paths, as_of)


def given(*messages: KnowledgeMessage) -> RootKnowledge:
    knowledge = RootKnowledge("family")
    for message in messages:
        knowledge.handle(message)
    return knowledge


def start(knowledge: RootKnowledge) -> int:
    """When a pass starts: the token its observations carry."""
    events = knowledge.handle(PassStarted())
    assert isinstance(events[0], PassOpened)
    return events[0].as_of


def lifecycle(knowledge: RootKnowledge) -> tuple[object, ...]:
    status = knowledge.status()
    return status["state"], status["verified"], [error["code"] for error in status["errors"]]


def extension_counts(base: KnowledgeBase, root_id: str = "family") -> dict[str, tuple[int, int]]:
    return {item["extension"]: (item["files"], item["bytes"]) for item in base.stats(root_id)["by_extension"]}


# Records and accounting.


def test_revision_changes_only_with_content() -> None:
    knowledge = given(observed(metadata("a")))
    assert knowledge.revision == 1
    assert knowledge.handle(observed(metadata("a"))) == []
    assert knowledge.handle(absent("missing")) == []
    assert knowledge.revision == 1
    knowledge.handle(observed(metadata("a", 2)))
    assert knowledge.revision == 2
    knowledge.handle(AcknowledgeMutation("a", "b", metadata("b")))
    assert knowledge.revision == 3
    assert knowledge.paths() == ["b"]


def test_prefix_snapshots_include_only_descendants() -> None:
    names = ["a", "a/b", "a/b/c", "a/b/d/e", "a/b-c", "a/b0", "a/bc", "z"]
    base = KnowledgeBase(["family"])
    base.dispatch("family", observed(*(metadata(name) for name in names)))
    assert base.paths("family") == sorted(names)
    assert base.paths("family", "a/b") == ["a/b/c", "a/b/d/e"]
    assert base.paths("family", "a") == ["a/b", "a/b-c", "a/b/c", "a/b/d/e", "a/b0", "a/bc"]
    assert base.has_descendants("family", "a/b")
    assert not base.has_descendants("family", "a/b/c")
    snapshot = base.paths("family")
    base.dispatch("family", absent("z"))
    assert "z" in snapshot


def test_extension_totals_follow_add_resize_rename_and_removal() -> None:
    base = KnowledgeBase(["family"])
    base.dispatch("family", observed(metadata("a/one.JPG", 10), metadata("two.jpg", 20)))
    assert extension_counts(base) == {".jpg": (2, 30)}
    base.dispatch("family", observed(metadata("two.jpg", 25)))
    assert extension_counts(base) == {".jpg": (2, 35)}
    base.dispatch("family", AcknowledgeMutation("two.jpg", "two.mp4", metadata("two.mp4", 25)))
    base.dispatch("family", ForgetProtections())
    assert extension_counts(base) == {".jpg": (1, 10), ".mp4": (1, 25)}
    base.dispatch("family", absent("a/one.JPG"))
    assert extension_counts(base) == {".mp4": (1, 25)}
    base.dispatch("family", absent("two.mp4"))
    assert base.stats("family")["by_extension"] == []


def test_repeated_paths_in_one_observation_apply_in_order() -> None:
    knowledge = given(observed(metadata("a.jpg", 1), metadata("a.jpg", 5)))
    assert knowledge.records["a.jpg"].size_bytes == 5
    assert knowledge.extension_totals() == [(".jpg", 1, 5)]
    assert knowledge.revision == 1


def test_stats_match_recomputation_after_random_changes() -> None:
    generator = random.Random(20261201)
    names = [f"d{d}/f{f}{extension}" for d in range(3) for f in range(5) for extension in (".jpg", ".MOV", ".mp3", ".txt", "")]
    base = KnowledgeBase(["family"])
    for _ in range(500):
        if generator.random() < 0.6:
            batch = tuple(metadata(generator.choice(names), generator.randrange(1000)) for _ in range(generator.randrange(1, 4)))
            base.dispatch("family", observed(*batch))
        else:
            base.dispatch("family", absent(*generator.sample(names, generator.randrange(1, 4))))
        expected: dict[str, list[int]] = {}
        for path in base.paths("family"):
            record = base.record("family", path)
            assert record is not None
            totals = expected.setdefault(extension_of(record.filename), [0, 0])
            totals[0] += 1
            totals[1] += record.size_bytes
        stats = base.stats("family")
        assert extension_counts(base) == {extension: (files, size) for extension, (files, size) in expected.items()}
        assert stats["total"] == {"files": len(base.paths("family")), "bytes": sum(size for _, size in expected.values())}
        for kind, totals in stats["by_kind"].items():
            matching = [value for extension, value in expected.items() if kind_of(extension) == kind]
            assert totals == {"files": sum(v[0] for v in matching), "bytes": sum(v[1] for v in matching)}


# Per-root epochs and protections.


def test_observation_older_than_a_mutation_is_ignored() -> None:
    knowledge = given(observed(metadata("source"), metadata("destination", 7)))
    as_of = start(knowledge)
    knowledge.handle(AcknowledgeMutation("source", "destination", metadata("destination")))
    # The pass saw the old state before the mutation: neither its records nor its absences may undo the mutation.
    assert knowledge.handle(observed(metadata("source"), metadata("destination", 7), as_of=as_of)) == []
    assert knowledge.handle(absent("destination", as_of=as_of)) == []
    assert knowledge.paths() == ["destination"]
    assert knowledge.records["destination"] == metadata("destination")
    # A pass that started after the mutation is not older than it.
    later = start(knowledge)
    knowledge.handle(observed(metadata("destination", 9), as_of=later))
    assert knowledge.records["destination"].size_bytes == 9


def test_absences_and_completion_are_ignored_after_a_newer_mutation_failure() -> None:
    knowledge = given(observed(metadata("kept")))
    as_of = start(knowledge)
    events = knowledge.handle(MutationNotIndexed("source", "destination", diagnostic("mutation_failed", "destination")))
    assert ReconciliationNeeded() in events
    assert knowledge.handle(absent("kept", as_of=as_of)) == []
    assert knowledge.handle(PassIncomplete(as_of, (diagnostic("access_denied"),))) == []
    assert knowledge.handle(PassCompleted(as_of, "ignored")) == []
    assert knowledge.paths() == ["kept"]
    assert lifecycle(knowledge) == ("error", False, ["mutation_failed"])
    assert knowledge.last_success is None
    # The retry pass starts after the failure, so it may complete and clears the failure.
    retry = start(knowledge)
    knowledge.handle(absent("kept", as_of=retry))
    knowledge.handle(PassCompleted(retry, "recovered"))
    assert (knowledge.paths(), lifecycle(knowledge), knowledge.mutation_failure) == ([], ("ready", True, []), 0)


def test_protections_are_dropped_when_the_pass_ends() -> None:
    knowledge = given(observed(metadata("source")))
    as_of = start(knowledge)
    knowledge.handle(AcknowledgeMutation("source", "destination", metadata("destination")))
    knowledge.handle(ForgetProtections())
    assert knowledge.protections == {}
    assert knowledge.handle(ForgetProtections()) == []
    knowledge.handle(observed(metadata("source"), as_of=as_of))
    assert knowledge.paths() == ["destination", "source"]


def test_each_root_counts_its_own_epochs_and_protections() -> None:
    base = KnowledgeBase(["one", "two"])
    base.dispatch("two", PassStarted())
    base.dispatch("one", AcknowledgeMutation("a", "b", metadata("b")))
    base.dispatch("two", ForgetProtections())
    events = base.dispatch("one", PassStarted())
    assert isinstance(events[0], PassOpened) and events[0].as_of == 2
    assert base.dispatch("one", observed(metadata("a"), as_of=0)) == []
    assert base.paths("one") == ["b"]


# Lifecycle state machine.


def test_new_root_is_scanning_unverified_and_empty() -> None:
    base = KnowledgeBase(["family"])
    assert base.status("family") == {
        "root_id": "family",
        "record_count": 0,
        "revision": 0,
        "state": "scanning",
        "verified": False,
        "last_successful_reconciliation_at": None,
        "errors": [],
    }
    with pytest.raises(MediaConfigurationError, match="Unknown media root"):
        base.status("other")
    with pytest.raises(MediaConfigurationError, match="Unknown media root"):
        base.dispatch("other", PassStarted())


def test_record_accessor_and_status_states() -> None:
    base = KnowledgeBase(["family"])
    base.dispatch("family", observed(metadata("z"), metadata("a")))
    assert base.record("family", "a") == metadata("a")
    assert base.record("family", "missing") is None
    with pytest.raises(MediaConfigurationError, match="Unknown media root"):
        base.record("other", "a")
    base.dispatch("family", PassFailed(diagnostic("reconciliation_failed")))
    base.dispatch("family", PassStarted())
    base.dispatch("family", PassIncomplete(0, ()))
    assert base.status("family")["state"] == "error"
    assert base.status("family")["errors"][0]["code"] == "reconciliation_failed"
    base.dispatch("family", PassCompleted(0, "recovered"))
    status = base.status("family")
    assert (status["state"], status["verified"], status["errors"]) == ("ready", True, [])
    assert status["last_successful_reconciliation_at"] == "recovered"
    base.dispatch("family", PassIncomplete(0, ()))
    assert base.status("family")["last_successful_reconciliation_at"] == "recovered"


def test_pass_after_success_is_reconciling_and_stays_verified() -> None:
    knowledge = given(PassStarted())
    assert (lifecycle(knowledge), knowledge.last_success) == (("scanning", False, []), None)
    knowledge.handle(PassCompleted(0, "first"))
    knowledge.handle(PassStarted())
    assert (lifecycle(knowledge), knowledge.last_success) == (("reconciling", True, []), "first")
    knowledge.handle(PassCompleted(0, "second"))
    assert (lifecycle(knowledge), knowledge.last_success) == (("ready", True, []), "second")


def test_reconciling_pass_that_does_not_succeed_drops_verification() -> None:
    knowledge = given(PassCompleted(0, "first"), PassStarted(), PassIncomplete(0, (diagnostic("access_denied", "nested"),)))
    assert (lifecycle(knowledge), knowledge.last_success) == (("degraded", False, ["access_denied"]), "first")
    knowledge.handle(PassStarted())
    assert (lifecycle(knowledge), knowledge.last_success) == (("scanning", False, []), "first")


def test_pass_in_error_state_keeps_the_error() -> None:
    knowledge = given(PassCompleted(0, "first"), MutationNotIndexed("a", "b", diagnostic("mutation_failed", "b")), PassStarted())
    assert (lifecycle(knowledge), knowledge.last_success) == (("error", False, ["mutation_failed"]), "first")


RUNNING_PASS = (PassStarted(),)
SUCCEEDED = (PassCompleted(0, "first"),)
RECONCILING = (*SUCCEEDED, PassStarted())
DEGRADED = (PassIncomplete(0, (diagnostic("access_denied"),)),)
FAILED = (PassFailed(diagnostic("reconciliation_failed")),)


@pytest.mark.parametrize(
    ("history", "message", "expected"),
    [
        (RUNNING_PASS, PassStarted(), ("scanning", False, [])),
        (RUNNING_PASS, PassCompleted(0, "now"), ("ready", True, [])),
        (RUNNING_PASS, PassIncomplete(0, (diagnostic("access_denied"),)), ("degraded", False, ["access_denied"])),
        (RUNNING_PASS, PassCancelled(diagnostic("cancelled")), ("degraded", False, ["cancelled"])),
        (SUCCEEDED, PassStarted(), ("reconciling", True, [])),
        (RECONCILING, PassCompleted(0, "now"), ("ready", True, [])),
        (RECONCILING, PassIncomplete(0, (diagnostic("access_denied"),)), ("degraded", False, ["access_denied"])),
        (RECONCILING, PassCancelled(diagnostic("cancelled")), ("degraded", False, ["cancelled"])),
        (DEGRADED, PassStarted(), ("scanning", False, [])),
        (SUCCEEDED, MutationNotIndexed("a", "b", diagnostic("mutation_failed")), ("error", False, ["mutation_failed"])),
        (RECONCILING, PassFailed(diagnostic("reconciliation_failed")), ("error", False, ["reconciliation_failed"])),
        (DEGRADED, WorkerFailed(diagnostic("worker_failed")), ("error", False, ["worker_failed"])),
        (FAILED, WorkerFailed(diagnostic("worker_failed")), ("error", False, ["worker_failed"])),
        (FAILED, PassStarted(), ("error", False, ["reconciliation_failed"])),
        (FAILED, PassIncomplete(0, (diagnostic("access_denied"),)), ("error", False, ["reconciliation_failed", "access_denied"])),
        (FAILED, PassCancelled(diagnostic("cancelled")), ("error", False, ["reconciliation_failed", "cancelled"])),
        (FAILED, PassCompleted(0, "now"), ("ready", True, [])),
    ],
)
def test_lifecycle_transition(history: tuple[KnowledgeMessage, ...], message: KnowledgeMessage, expected: tuple[object, ...]) -> None:
    knowledge = given(*history)
    knowledge.handle(message)
    assert lifecycle(knowledge) == expected


def test_errors_absorbed_by_an_error_state_are_capped() -> None:
    knowledge = given(*FAILED)
    knowledge.handle(PassIncomplete(0, tuple(diagnostic(f"e{n}") for n in range(150))))
    assert len(knowledge.status()["errors"]) == ERROR_LIMIT
    knowledge.handle(PassCancelled(diagnostic("cancelled")))
    assert len(knowledge.status()["errors"]) == ERROR_LIMIT


# KnowledgeBase queries and listeners.


def test_stats_of_a_verified_root() -> None:
    base = KnowledgeBase(["family"])
    base.dispatch("family", observed(metadata("a.jpg", 10), metadata("b.jpg", 20), metadata("c.mp4", 100), metadata("d.json", 5)))
    base.dispatch("family", PassCompleted(0, "now"))
    stats = base.stats("family")
    assert stats == {
        **base.status("family"),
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
    base = KnowledgeBase(["family"])
    empty = base.stats("family")
    assert (empty["state"], empty["verified"], empty["last_successful_reconciliation_at"]) == ("scanning", False, None)
    assert empty["total"] == {"files": 0, "bytes": 0}
    assert all(totals == {"files": 0, "bytes": 0} for totals in empty["by_kind"].values())
    base.dispatch("family", observed(metadata("README", 3), metadata(".DS_Store", 4)))
    partial = base.stats("family")
    assert (partial["state"], partial["verified"], partial["record_count"]) == ("scanning", False, 2)
    assert partial["by_extension"] == [{"extension": "", "kind": "other", "files": 2, "bytes": 7}]
    assert partial["media"] == {"files": 0, "bytes": 0}
    with pytest.raises(MediaConfigurationError, match="Unknown media root"):
        base.stats("other")


def test_per_extension_breakdown_is_capped_with_a_remainder() -> None:
    base = KnowledgeBase(["family"])
    # Extension .e00 has 60 files, .e01 has 59, ... .e59 has 1, so the order is fully determined by file count.
    base.dispatch("family", observed(*(metadata(f"{n}-{i}.e{n:02d}", 2) for n in range(60) for i in range(60 - n))))
    stats = base.stats("family")
    assert [item["extension"] for item in stats["by_extension"]] == [f".e{n:02d}" for n in range(50)]
    rest = sum(60 - n for n in range(50, 60))
    assert stats["other_extensions"] == {"extensions": 10, "files": rest, "bytes": 2 * rest}
    assert stats["total"]["files"] == sum(range(1, 61))


def test_ties_are_ordered_by_extension() -> None:
    base = KnowledgeBase(["family"])
    base.dispatch("family", observed(metadata("b.png"), metadata("a.gif"), metadata("c")))
    assert [item["extension"] for item in base.stats("family")["by_extension"]] == ["", ".gif", ".png"]


@pytest.mark.parametrize(
    ("history", "message", "notified"),
    [
        ((), observed(metadata("a")), True),
        ((observed(metadata("a")),), observed(metadata("a")), False),
        ((observed(metadata("a")),), absent("a"), True),
        ((), absent("missing"), False),
        ((), AcknowledgeMutation("a", "b", metadata("b")), True),
        ((), PassStarted(), False),
        (SUCCEEDED, PassStarted(), False),
        ((), PassCompleted(0, "now"), True),
        (SUCCEEDED, PassCompleted(0, "again"), True),
        ((), PassIncomplete(0, ()), True),
        ((), PassCancelled(diagnostic("cancelled")), True),
        ((), PassFailed(diagnostic("reconciliation_failed")), True),
        ((), WorkerFailed(diagnostic("worker_failed")), True),
        ((), MutationNotIndexed("a", "b", diagnostic("mutation_failed")), True),
        (FAILED, PassStarted(), False),
        (FAILED, PassIncomplete(0, (diagnostic("access_denied"),)), False),
        (FAILED, PassCancelled(diagnostic("cancelled")), False),
        ((AcknowledgeMutation("a", "b", None),), ForgetProtections(), False),
    ],
)
def test_listeners_hear_content_and_lifecycle_changes(
    history: tuple[KnowledgeMessage, ...], message: KnowledgeMessage, notified: bool
) -> None:
    base = KnowledgeBase(["family"])
    for earlier in history:
        base.dispatch("family", earlier)
    calls: list[str] = []
    base.subscribe(calls.append)
    base.dispatch("family", message)
    assert calls == (["family"] if notified else [])
