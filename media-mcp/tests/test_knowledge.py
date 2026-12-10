"""Given/when/then tests of RootKnowledge and KnowledgeBase: no threads, no clock, no filesystem."""

import json
import random
from pathlib import Path

import pytest

from media_server.knowledge import (
    ERROR_LIMIT,
    Degraded,
    DirectoryKnowledge,
    Error,
    KnowledgeBase,
    Ready,
    Reconciling,
    RootKnowledge,
    RootState,
    Scanning,
    commands,
    events,
)
from media_server.media_index import DirectoryListing, DirectoryMetadata, ExcludedDirectory, FileMetadata, MediaIndexDiagnostic
from media_server.media_kinds import extension_of, kind_of


def metadata(path: str, size: int = 1) -> FileMetadata:
    return FileMetadata(Path(path).name, path, size, "2026-01-01T00:00:00+00:00")


def diagnostic(code: str, path: str = ".") -> MediaIndexDiagnostic:
    return MediaIndexDiagnostic(path, code, f"Simulated {code}.")


def observed(*records: FileMetadata, as_of: int = 0) -> commands.ReportFilesObserved:
    return commands.ReportFilesObserved(records, as_of)


def absent(*paths: str, as_of: int = 0) -> commands.ReportPathsObservedAbsent:
    return commands.ReportPathsObservedAbsent(paths, as_of)


def directories(*paths: str, time: int = 1, excluded: tuple[str, ...] = ()) -> commands.ReportDirectoriesObserved:
    return commands.ReportDirectoriesObserved(tuple(DirectoryMetadata(path, time, path in excluded) for path in paths), 0)


def listing(path: str, *files: FileMetadata, subdirectories: tuple[str, ...] = (), time: int = 2, failed: bool = False) -> DirectoryListing:
    return DirectoryListing(path, time, files, subdirectories, (diagnostic("incomplete", path),) if failed else ())


def given(*messages: commands.KnowledgeCommand) -> RootKnowledge:
    knowledge = RootKnowledge()
    for message in messages:
        knowledge.handle(message)
    return knowledge


def start(knowledge: RootKnowledge) -> int:
    """When a full pass starts: the token its observations carry."""
    outcomes = knowledge.handle(commands.ReportPassStarted())
    assert isinstance(outcomes[0], events.PassOpened)
    return outcomes[0].as_of


def start_light(knowledge: RootKnowledge) -> int:
    outcomes = knowledge.handle(commands.ReportLightPassStarted())
    assert isinstance(outcomes[0], events.LightPassOpened)
    return outcomes[0].as_of


def summary(knowledge: RootKnowledge) -> tuple[object, ...]:
    """The status state object and the error codes."""
    status = knowledge.status()
    return status["state"], [error["code"] for error in status["errors"]]


def extension_counts(base: KnowledgeBase) -> dict[str, tuple[int, int]]:
    return {item["extension"]: (item["files"], item["bytes"]) for item in base.stats()["by_extension"]}


# Records and accounting.


def test_revision_changes_only_with_content() -> None:
    knowledge = given(observed(metadata("a")))
    assert knowledge.revision == 1
    assert knowledge.handle(observed(metadata("a"))) == []
    assert knowledge.handle(absent("missing")) == []
    assert knowledge.revision == 1
    knowledge.handle(observed(metadata("a", 2)))
    assert knowledge.revision == 2
    knowledge.handle(commands.AcknowledgeMutation("a", "b", metadata("b")))
    assert knowledge.revision == 3
    assert knowledge.paths() == ["b"]


def test_prefix_snapshots_include_only_descendants() -> None:
    names = ["a", "a/b", "a/b/c", "a/b/d/e", "a/b-c", "a/b0", "a/bc", "z"]
    base = KnowledgeBase()
    base.handle(observed(*(metadata(name) for name in names)))
    assert base.paths() == sorted(names)
    assert base.paths("a/b") == ["a/b/c", "a/b/d/e"]
    assert base.paths("a") == ["a/b", "a/b-c", "a/b/c", "a/b/d/e", "a/b0", "a/bc"]
    assert base.has_descendants("a/b")
    assert not base.has_descendants("a/b/c")
    snapshot = base.paths()
    base.handle(absent("z"))
    assert "z" in snapshot


def test_extension_totals_follow_add_resize_rename_and_removal() -> None:
    base = KnowledgeBase()
    base.handle(observed(metadata("a/one.JPG", 10), metadata("two.jpg", 20)))
    assert extension_counts(base) == {".jpg": (2, 30)}
    base.handle(observed(metadata("two.jpg", 25)))
    assert extension_counts(base) == {".jpg": (2, 35)}
    base.handle(commands.AcknowledgeMutation("two.jpg", "two.mp4", metadata("two.mp4", 25)))
    base.handle(commands.ForgetProtections())
    assert extension_counts(base) == {".jpg": (1, 10), ".mp4": (1, 25)}
    base.handle(absent("a/one.JPG"))
    assert extension_counts(base) == {".mp4": (1, 25)}
    base.handle(absent("two.mp4"))
    assert base.stats()["by_extension"] == []


def test_repeated_paths_in_one_observation_apply_in_order() -> None:
    knowledge = given(observed(metadata("a.jpg", 1), metadata("a.jpg", 5)))
    assert knowledge.records["a.jpg"].size_bytes == 5
    assert knowledge.extension_totals() == [(".jpg", 1, 5)]
    assert knowledge.revision == 1


def test_stats_match_recomputation_after_random_changes() -> None:
    generator = random.Random(20261201)
    names = [f"d{d}/f{f}{extension}" for d in range(3) for f in range(5) for extension in (".jpg", ".MOV", ".mp3", ".txt", "")]
    base = KnowledgeBase()
    for _ in range(500):
        if generator.random() < 0.6:
            batch = tuple(metadata(generator.choice(names), generator.randrange(1000)) for _ in range(generator.randrange(1, 4)))
            base.handle(observed(*batch))
        else:
            base.handle(absent(*generator.sample(names, generator.randrange(1, 4))))
        expected: dict[str, list[int]] = {}
        for path in base.paths():
            record = base.record(path)
            assert record is not None
            totals = expected.setdefault(extension_of(record.filename), [0, 0])
            totals[0] += 1
            totals[1] += record.size_bytes
        stats = base.stats()
        assert extension_counts(base) == {extension: (files, size) for extension, (files, size) in expected.items()}
        assert stats["total"] == {"files": len(base.paths()), "bytes": sum(size for _, size in expected.values())}
        for kind, totals in stats["by_kind"].items():
            matching = [value for extension, value in expected.items() if kind_of(extension) == kind]
            assert totals == {"files": sum(v[0] for v in matching), "bytes": sum(v[1] for v in matching)}


# Per-root epochs and protections.


def test_observation_older_than_a_mutation_is_ignored() -> None:
    knowledge = given(observed(metadata("source"), metadata("destination", 7)))
    as_of = start(knowledge)
    knowledge.handle(commands.AcknowledgeMutation("source", "destination", metadata("destination")))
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
    knowledge = given(observed(metadata("kept")), directories("", "gone"))
    as_of = start(knowledge)
    outcomes = knowledge.handle(commands.ReportMutationNotIndexed("source", "destination", diagnostic("mutation_failed", "destination")))
    assert events.ReconciliationNeeded() in outcomes
    assert knowledge.handle(absent("kept", as_of=as_of)) == []
    assert knowledge.handle(commands.ReportDirectoriesObservedAbsent(("gone",), as_of)) == []
    # The pass proves nothing, but it has ended, and with it discovery.
    assert knowledge.handle(commands.ReportPassIncomplete(as_of, (diagnostic("access_denied"),), "t1")) == [events.FullPassEnded()]
    assert knowledge.handle(commands.ReportPassCompleted(as_of, "ignored")) == []
    assert knowledge.paths() == ["kept"]
    assert "gone" in knowledge.directories
    assert summary(knowledge) == ({"name": "error"}, ["mutation_failed"])
    assert knowledge.full_pass_ended and not knowledge.light_pass_allowed()
    # The retry pass starts after the failure, so it may complete and clears the failure.
    retry = start(knowledge)
    knowledge.handle(absent("kept", as_of=retry))
    knowledge.handle(commands.ReportPassCompleted(retry, "recovered"))
    assert (knowledge.paths(), knowledge.state, knowledge.mutation_failure) == ([], Ready("recovered", "recovered"), 0)


def test_protections_are_dropped_when_the_pass_ends() -> None:
    knowledge = given(observed(metadata("source")))
    as_of = start(knowledge)
    knowledge.handle(commands.AcknowledgeMutation("source", "destination", metadata("destination")))
    knowledge.handle(commands.ForgetProtections())
    assert knowledge.protections == {}
    assert knowledge.handle(commands.ForgetProtections()) == []
    knowledge.handle(observed(metadata("source"), as_of=as_of))
    assert knowledge.paths() == ["destination", "source"]


# Knowledge of directories from full passes.


def test_full_pass_records_directories_and_forgets_unseen_ones_only_when_complete() -> None:
    knowledge = given(directories("", "a", "a/b", "x", excluded=("x",)))
    assert knowledge.directories == {
        "": DirectoryKnowledge(1, False),
        "a": DirectoryKnowledge(1, False),
        "a/b": DirectoryKnowledge(1, False),
        "x": DirectoryKnowledge(1, True),
    }
    as_of = start(knowledge)
    knowledge.handle(commands.ReportDirectoriesObserved((DirectoryMetadata("a", 5, False),), as_of))
    knowledge.handle(commands.ReportPassIncomplete(as_of, (diagnostic("access_denied", "a/b"),), "t1"))
    assert sorted(knowledge.directories) == ["", "a", "a/b", "x"]
    assert knowledge.directories["a"] == DirectoryKnowledge(5, False)
    as_of = start(knowledge)
    knowledge.handle(commands.ReportDirectoriesObservedAbsent(("a/b", "x", "never-known"), as_of))
    knowledge.handle(commands.ReportPassCompleted(as_of, "t2"))
    assert sorted(knowledge.directories) == ["", "a"]


# Light passes.


def light_given(*records: FileMetadata) -> RootKnowledge:
    """A ready root after a full pass that saw the given files and every directory above them."""
    known = {""}
    for record in records:
        parts = record.relative_path.split("/")[:-1]
        known.update("/".join(parts[: index + 1]) for index in range(len(parts)))
    knowledge = given(observed(*records), directories(*known))
    knowledge.handle(commands.ReportPassCompleted(0, "full"))
    return knowledge


def test_light_listing_learns_a_new_file_and_forgets_a_missing_one() -> None:
    knowledge = light_given(metadata("a/old.jpg"), metadata("a/kept.jpg"), metadata("a/b/deep.jpg"))
    as_of = start_light(knowledge)
    outcomes = knowledge.handle(
        commands.ReportDirectoryListed(listing("a", metadata("a/kept.jpg"), metadata("a/new.jpg"), subdirectories=("a/b",)), as_of)
    )
    assert knowledge.paths() == ["a/b/deep.jpg", "a/kept.jpg", "a/new.jpg"]
    assert knowledge.directories["a"] == DirectoryKnowledge(2, False)
    assert not any(isinstance(event, events.UnknownDirectoriesFound) for event in outcomes)


def test_light_listing_forgets_a_missing_subdirectory_with_its_subtree() -> None:
    knowledge = light_given(metadata("a/b/one.jpg"), metadata("a/b/c/two.jpg"), metadata("a/bc/other.jpg"))
    as_of = start_light(knowledge)
    knowledge.handle(commands.ReportDirectoryListed(listing("a", subdirectories=("a/bc",)), as_of))
    assert knowledge.paths() == ["a/bc/other.jpg"]
    assert sorted(knowledge.directories) == ["", "a", "a/bc"]


def test_light_listing_reports_unknown_subdirectories() -> None:
    knowledge = light_given(metadata("a/one.jpg"))
    as_of = start_light(knowledge)
    outcomes = knowledge.handle(commands.ReportDirectoryListed(listing("", subdirectories=("a", "moved")), as_of))
    assert events.UnknownDirectoriesFound(("moved",)) in outcomes
    assert knowledge.paths() == ["a/one.jpg"]


def test_subtree_walk_forgets_unseen_paths_only_when_complete() -> None:
    knowledge = light_given(metadata("s/stale.jpg"), metadata("s/kept.jpg"), metadata("s/t/gone.jpg"))
    as_of = start_light(knowledge)
    incomplete = commands.ReportSubtreeWalked("s", frozenset({"s/kept.jpg"}), frozenset({"s"}), (diagnostic("incomplete", "s/t"),), as_of)
    knowledge.handle(incomplete)
    assert knowledge.paths() == ["s/kept.jpg", "s/stale.jpg", "s/t/gone.jpg"]
    knowledge.handle(commands.ReportSubtreeWalked("s", frozenset({"s/kept.jpg"}), frozenset({"s"}), (), as_of))
    assert knowledge.paths() == ["s/kept.jpg"]
    assert sorted(knowledge.directories) == ["", "s"]


def test_marker_forgets_the_subtree_and_marks_the_directory_excluded() -> None:
    knowledge = light_given(metadata("a/one.jpg"), metadata("a/b/two.jpg"), metadata("c.jpg"))
    as_of = start_light(knowledge)
    knowledge.handle(commands.ReportDirectoryListed(ExcludedDirectory("a", 7), as_of))
    assert knowledge.paths() == ["c.jpg"]
    assert knowledge.directories["a"] == DirectoryKnowledge(7, True)
    assert "a/b" not in knowledge.directories
    # The marker is removed later: the directory is listed again and its subdirectories are found anew.
    outcomes = knowledge.handle(commands.ReportDirectoryListed(listing("a", metadata("a/one.jpg"), subdirectories=("a/b",), time=8), as_of))
    assert events.UnknownDirectoriesFound(("a/b",)) in outcomes
    assert knowledge.directories["a"] == DirectoryKnowledge(8, False)
    assert knowledge.paths() == ["a/one.jpg", "c.jpg"]


def test_incomplete_listing_keeps_what_it_saw_and_forgets_nothing() -> None:
    knowledge = light_given(metadata("a/old.jpg"), metadata("a/b/deep.jpg"))
    as_of = start_light(knowledge)
    outcomes = knowledge.handle(
        commands.ReportDirectoryListed(listing("a", metadata("a/new.jpg"), subdirectories=("a/c",), failed=True), as_of)
    )
    assert knowledge.paths() == ["a/b/deep.jpg", "a/new.jpg", "a/old.jpg"]
    assert knowledge.directories["a"] == DirectoryKnowledge(1, False)
    assert events.UnknownDirectoriesFound(("a/c",)) in outcomes
    assert events.ReconciliationNeeded() in outcomes


def test_light_listing_leaves_paths_protected_by_a_newer_mutation() -> None:
    knowledge = light_given(metadata("a/source.jpg"))
    as_of = start_light(knowledge)
    knowledge.handle(commands.AcknowledgeMutation("a/source.jpg", "a/destination.jpg", metadata("a/destination.jpg")))
    # The listing was taken before the rename: it still shows the source and not the destination.
    knowledge.handle(commands.ReportDirectoryListed(listing("a", metadata("a/source.jpg")), as_of))
    assert knowledge.paths() == ["a/destination.jpg"]


def test_light_pass_moves_only_the_listing_time() -> None:
    knowledge = light_given(metadata("a.jpg"))
    as_of = start_light(knowledge)
    knowledge.handle(commands.ReportLightPassEnded(as_of, "light"))
    assert knowledge.state == Ready("full", "light")
    knowledge.handle(commands.ReportPassStarted())
    assert knowledge.state == Reconciling("full", "light")


# Light pass errors.


def test_light_failure_in_ready_is_reported_and_requests_a_full_pass() -> None:
    knowledge = light_given(metadata("a/one.jpg"))
    as_of = start_light(knowledge)
    outcomes = knowledge.handle(commands.ReportDirectoryUnobservable(diagnostic("unobservable", "a"), as_of))
    assert events.ReconciliationNeeded() in outcomes
    assert summary(knowledge)[1] == []  # Visible once the light pass ends.
    knowledge.handle(commands.ReportLightPassEnded(as_of, "light"))
    assert summary(knowledge) == ({"name": "ready", "verified_at": "full", "lists_checked_at": "light"}, ["unobservable"])
    assert knowledge.paths() == ["a/one.jpg"]


def test_light_failure_in_degraded_waits_for_the_full_pass_interval() -> None:
    knowledge = given(directories(""), commands.ReportPassIncomplete(0, (diagnostic("access_denied", "x"),), "full"))
    as_of = start_light(knowledge)
    outcomes = knowledge.handle(commands.ReportDirectoryUnobservable(diagnostic("unobservable", "a"), as_of))
    assert events.ReconciliationNeeded() not in outcomes
    knowledge.handle(commands.ReportLightPassEnded(as_of, "light"))
    assert summary(knowledge) == ({"name": "degraded", "lists_checked_at": "light"}, ["access_denied", "unobservable"])


def test_light_errors_are_replaced_by_the_next_light_pass_and_cleared_by_a_full_pass() -> None:
    knowledge = light_given(metadata("a/one.jpg"))
    as_of = start_light(knowledge)
    knowledge.handle(commands.ReportDirectoryUnobservable(diagnostic("unobservable", "a"), as_of))
    knowledge.handle(commands.ReportLightPassEnded(as_of, "light1"))
    as_of = start_light(knowledge)
    knowledge.handle(commands.ReportLightPassEnded(as_of, "light2"))
    assert summary(knowledge)[1] == []
    as_of = start_light(knowledge)
    knowledge.handle(commands.ReportDirectoryUnobservable(diagnostic("unobservable", "a"), as_of))
    knowledge.handle(commands.ReportLightPassEnded(as_of, "light3"))
    as_of = start(knowledge)
    knowledge.handle(commands.ReportPassCompleted(as_of, "full2"))
    assert summary(knowledge) == ({"name": "ready", "verified_at": "full2", "lists_checked_at": "full2"}, [])


@pytest.mark.parametrize(
    ("history", "allowed"),
    [
        ((), False),
        ((commands.ReportPassStarted(),), False),
        ((commands.ReportPassCompleted(0, "t"),), True),
        ((commands.ReportPassCompleted(0, "t"), commands.ReportPassStarted()), False),
        ((commands.ReportPassIncomplete(0, (), "t"),), True),
        ((commands.ReportPassCancelled(diagnostic("cancelled"), "t"),), True),
        ((commands.ReportPassFailed(diagnostic("reconciliation_failed")),), False),
        ((commands.ReportPassCompleted(0, "t"), commands.ReportMutationNotIndexed("a", "b", diagnostic("mutation_failed"))), False),
    ],
)
def test_light_passes_run_only_after_a_full_pass_in_ready_or_degraded(
    history: tuple[commands.KnowledgeCommand, ...], allowed: bool
) -> None:
    assert given(*history).light_pass_allowed() is allowed


# State union and status.


def test_new_root_is_scanning_and_empty() -> None:
    base = KnowledgeBase()
    assert base.status() == {"record_count": 0, "revision": 0, "state": {"name": "scanning"}, "errors": []}
    assert not base.full_pass_ended()


def test_record_accessor_and_status_states() -> None:
    base = KnowledgeBase()
    base.handle(observed(metadata("z"), metadata("a")))
    assert base.record("a") == metadata("a")
    assert base.record("missing") is None
    base.handle(commands.ReportPassFailed(diagnostic("reconciliation_failed")))
    base.handle(commands.ReportPassStarted())
    base.handle(commands.ReportPassIncomplete(0, (), "t1"))
    assert base.status()["state"] == {"name": "error"}
    assert base.status()["errors"][0]["code"] == "reconciliation_failed"
    base.handle(commands.ReportPassCompleted(0, "recovered"))
    status = base.status()
    assert (status["state"], status["errors"]) == ({"name": "ready", "verified_at": "recovered", "lists_checked_at": "recovered"}, [])
    base.handle(commands.ReportPassIncomplete(0, (), "later"))
    assert base.status()["state"] == {"name": "degraded", "lists_checked_at": "later"}


def test_successful_pass_followed_by_an_error_has_no_verified_time() -> None:
    knowledge = given(
        commands.ReportPassCompleted(0, "first"),
        commands.ReportPassStarted(),
        commands.ReportPassFailed(diagnostic("reconciliation_failed", "nested/a")),
    )
    state, codes = summary(knowledge)
    assert state == {"name": "error"} and codes == ["reconciliation_failed"]
    assert knowledge.status()["errors"][0]["relative_path"] == "nested/a"


def test_reconciliation_keeps_a_verified_root_verified() -> None:
    knowledge = given(commands.ReportPassStarted())
    assert knowledge.status()["state"] == {"name": "scanning"}
    knowledge.handle(commands.ReportPassCompleted(0, "first"))
    knowledge.handle(commands.ReportPassStarted())
    assert knowledge.status()["state"] == {"name": "reconciling", "verified_at": "first", "lists_checked_at": "first"}
    knowledge.handle(commands.ReportPassCompleted(0, "second"))
    assert knowledge.status()["state"] == {"name": "ready", "verified_at": "second", "lists_checked_at": "second"}


def test_reconciling_pass_that_does_not_succeed_drops_verification() -> None:
    knowledge = given(
        commands.ReportPassCompleted(0, "first"),
        commands.ReportPassStarted(),
        commands.ReportPassIncomplete(0, (diagnostic("access_denied", "nested"),), "second"),
    )
    assert summary(knowledge) == ({"name": "degraded", "lists_checked_at": "second"}, ["access_denied"])
    knowledge.handle(commands.ReportPassStarted())
    assert summary(knowledge) == ({"name": "scanning"}, [])


def test_pass_in_error_state_keeps_the_error() -> None:
    knowledge = given(
        commands.ReportPassCompleted(0, "first"),
        commands.ReportMutationNotIndexed("a", "b", diagnostic("mutation_failed", "b")),
        commands.ReportPassStarted(),
    )
    assert summary(knowledge) == ({"name": "error"}, ["mutation_failed"])


RUNNING = (commands.ReportPassStarted(),)
READY = (commands.ReportPassCompleted(0, "v"),)
RECONCILING = (*READY, commands.ReportPassStarted())
DEGRADED = (commands.ReportPassIncomplete(0, (diagnostic("access_denied"),), "l"),)
ERROR = (commands.ReportPassFailed(diagnostic("reconciliation_failed")),)
FAILURE = diagnostic("failure")
NOT_INDEXED = commands.ReportMutationNotIndexed("a", "b", diagnostic("mutation_failed"))


@pytest.mark.parametrize(
    ("history", "message", "expected"),
    [
        # Ready(v, l) + PassStarted -> Reconciling(v, l)
        (READY, commands.ReportPassStarted(), Reconciling("v", "v")),
        # any other + PassStarted -> Scanning, except Error, which stays Error
        ((), commands.ReportPassStarted(), Scanning()),
        (RECONCILING, commands.ReportPassStarted(), Scanning()),
        (DEGRADED, commands.ReportPassStarted(), Scanning()),
        (ERROR, commands.ReportPassStarted(), Error((diagnostic("reconciliation_failed"),))),
        # Scanning, Reconciling, Error + PassCompleted(t) -> Ready(t, t)
        (RUNNING, commands.ReportPassCompleted(0, "t"), Ready("t", "t")),
        (RECONCILING, commands.ReportPassCompleted(0, "t"), Ready("t", "t")),
        (ERROR, commands.ReportPassCompleted(0, "t"), Ready("t", "t")),
        # Scanning, Reconciling + PassIncomplete(t) -> Degraded(t)
        (RUNNING, commands.ReportPassIncomplete(0, (FAILURE,), "t"), Degraded("t", (FAILURE,))),
        (RECONCILING, commands.ReportPassIncomplete(0, (FAILURE,), "t"), Degraded("t", (FAILURE,))),
        # Error + PassIncomplete / PassCancelled -> Error with errors appended
        (ERROR, commands.ReportPassIncomplete(0, (FAILURE,), "t"), Error((diagnostic("reconciliation_failed"), FAILURE))),
        (ERROR, commands.ReportPassCancelled(FAILURE, "t"), Error((diagnostic("reconciliation_failed"), FAILURE))),
        # Scanning, Reconciling + PassCancelled(t) -> Degraded(t)
        (RUNNING, commands.ReportPassCancelled(FAILURE, "t"), Degraded("t", (FAILURE,))),
        (RECONCILING, commands.ReportPassCancelled(FAILURE, "t"), Degraded("t", (FAILURE,))),
        # Ready(v, l) / Degraded(l) + LightPassEnded(t) -> Ready(v, t) / Degraded(t)
        (READY, commands.ReportLightPassEnded(0, "t"), Ready("v", "t")),
        (DEGRADED, commands.ReportLightPassEnded(0, "t"), Degraded("t", (diagnostic("access_denied"),))),
        # any + MutationNotIndexed, PassFailed, WorkerFailed -> Error
        (READY, commands.ReportMutationNotIndexed("a", "b", FAILURE), Error((FAILURE,))),
        (RECONCILING, commands.ReportPassFailed(FAILURE), Error((FAILURE,))),
        (DEGRADED, commands.ReportWorkerFailed(FAILURE), Error((FAILURE,))),
        (ERROR, commands.ReportWorkerFailed(FAILURE), Error((FAILURE,))),
    ],
)
def test_state_transition(history: tuple[commands.KnowledgeCommand, ...], message: commands.KnowledgeCommand, expected: RootState) -> None:
    knowledge = given(*history)
    knowledge.handle(message)
    assert knowledge.state == expected


def test_errors_absorbed_by_an_error_state_are_capped() -> None:
    knowledge = given(*ERROR)
    knowledge.handle(commands.ReportPassIncomplete(0, tuple(diagnostic(f"e{n}") for n in range(150)), "t"))
    assert len(knowledge.status()["errors"]) == ERROR_LIMIT
    knowledge.handle(commands.ReportPassCancelled(diagnostic("cancelled"), "t"))
    assert len(knowledge.status()["errors"]) == ERROR_LIMIT


def _values(value: object) -> list[object]:
    if isinstance(value, dict):
        return [item for nested in value.values() for item in _values(nested)]
    if isinstance(value, list):
        return [item for nested in value for item in _values(nested)]
    return [value]


@pytest.mark.parametrize("history", [(), RUNNING, READY, RECONCILING, DEGRADED, ERROR, (*READY, commands.ReportLightPassEnded(0, "l"))])
def test_no_status_value_is_null(history: tuple[commands.KnowledgeCommand, ...]) -> None:
    base = KnowledgeBase()
    for message in history:
        base.handle(message)
    base.handle(observed(metadata("a.jpg")))
    for response in (base.status(), base.stats()):
        assert None not in _values(response)
        assert "verified" not in response and "last_successful_reconciliation_at" not in response


# KnowledgeBase queries and listeners.


def test_stats_of_a_verified_root() -> None:
    base = KnowledgeBase()
    base.handle(observed(metadata("a.jpg", 10), metadata("b.jpg", 20), metadata("c.mp4", 100), metadata("d.json", 5)))
    base.handle(commands.ReportPassCompleted(0, "now"))
    stats = base.stats()
    assert stats == {
        **base.status(),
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
    assert stats["state"] == {"name": "ready", "verified_at": "now", "lists_checked_at": "now"}


def test_stats_while_scanning() -> None:
    base = KnowledgeBase()
    empty = base.stats()
    assert empty["state"] == {"name": "scanning"}
    assert empty["total"] == {"files": 0, "bytes": 0}
    assert all(totals == {"files": 0, "bytes": 0} for totals in empty["by_kind"].values())
    base.handle(observed(metadata("README", 3), metadata(".DS_Store", 4)))
    partial = base.stats()
    assert (partial["state"], partial["record_count"]) == ({"name": "scanning"}, 2)
    assert partial["by_extension"] == [{"extension": "", "kind": "other", "files": 2, "bytes": 7}]
    assert partial["media"] == {"files": 0, "bytes": 0}


def test_per_extension_breakdown_is_capped_with_a_remainder() -> None:
    base = KnowledgeBase()
    # Extension .e00 has 60 files, .e01 has 59, ... .e59 has 1, so the order is fully determined by file count.
    base.handle(observed(*(metadata(f"{n}-{i}.e{n:02d}", 2) for n in range(60) for i in range(60 - n))))
    stats = base.stats()
    assert [item["extension"] for item in stats["by_extension"]] == [f".e{n:02d}" for n in range(50)]
    rest = sum(60 - n for n in range(50, 60))
    assert stats["other_extensions"] == {"extensions": 10, "files": rest, "bytes": 2 * rest}
    assert stats["total"]["files"] == sum(range(1, 61))


def test_ties_are_ordered_by_extension() -> None:
    base = KnowledgeBase()
    base.handle(observed(metadata("b.png"), metadata("a.gif"), metadata("c")))
    assert [item["extension"] for item in base.stats()["by_extension"]] == ["", ".gif", ".png"]


def test_directory_queries_list_parents_before_children() -> None:
    base = KnowledgeBase()
    base.handle(directories("a/b", "", "a-b", "a"))
    assert base.directory_paths() == ["", "a", "a-b", "a/b"]
    assert base.directory("a") == DirectoryKnowledge(1, False)
    assert base.directory("missing") is None


@pytest.mark.parametrize(
    ("history", "message", "change"),
    [
        ((), observed(metadata("a")), events.FilesDiscovered()),
        ((observed(metadata("a")),), observed(metadata("a")), None),
        ((observed(metadata("a")),), absent("a"), events.ContentChanged()),
        ((), absent("missing"), None),
        ((), commands.AcknowledgeMutation("a", "b", metadata("b")), events.ContentChanged()),
        ((), commands.ReportPassStarted(), None),
        (READY, commands.ReportPassStarted(), None),
        ((), commands.ReportPassCompleted(0, "now"), events.DiscoveryEnded()),
        (READY, commands.ReportPassCompleted(0, "again"), events.StatusChanged()),
        ((), commands.ReportPassIncomplete(0, (), "t"), events.DiscoveryEnded()),
        ((), commands.ReportPassCancelled(diagnostic("cancelled"), "t"), events.DiscoveryEnded()),
        ((), commands.ReportPassFailed(diagnostic("reconciliation_failed")), events.DiscoveryEnded()),
        ((), commands.ReportWorkerFailed(diagnostic("worker_failed")), events.DiscoveryEnded()),
        (READY, commands.ReportWorkerFailed(diagnostic("worker_failed")), events.StatusChanged()),
        ((), commands.ReportMutationNotIndexed("a", "b", diagnostic("mutation_failed")), events.StatusChanged()),
        (ERROR, commands.ReportPassStarted(), None),
        (ERROR, commands.ReportPassIncomplete(0, (diagnostic("access_denied"),), "t"), None),
        (ERROR, commands.ReportPassCancelled(diagnostic("cancelled"), "t"), None),
        ((commands.AcknowledgeMutation("a", "b", None),), commands.ForgetProtections(), None),
        # Discovery also updates records; after it ends, the same observation is an ordinary change.
        ((observed(metadata("a")),), observed(metadata("a", 2)), events.FilesDiscovered()),
        (READY, observed(metadata("a")), events.ContentChanged()),
        ((commands.ReportPassFailed(diagnostic("reconciliation_failed")),), observed(metadata("a")), events.ContentChanged()),
        # A later pass that does not succeed.
        (READY, commands.ReportPassIncomplete(0, (), "t"), events.StatusChanged()),
        # Discovery ends although a mutation could not be indexed during it, so that the pass proves nothing.
        ((NOT_INDEXED,), commands.ReportPassCompleted(0, "t"), events.DiscoveryEnded()),
        ((NOT_INDEXED,), commands.ReportPassIncomplete(0, (), "t"), events.DiscoveryEnded()),
        ((*READY, NOT_INDEXED), commands.ReportPassCompleted(0, "t"), None),
        # Discovery ends although the state stays an error.
        ((NOT_INDEXED,), commands.ReportPassCancelled(diagnostic("cancelled"), "t"), events.DiscoveryEnded()),
        # A light pass wakes listeners only when it changes the index.
        (READY, commands.ReportLightPassStarted(), None),
        (READY, directories("a"), None),
        ((*READY, directories("a")), commands.ReportDirectoryListed(listing("a"), 0), None),
        ((*READY, directories("a")), commands.ReportDirectoryListed(listing("a", metadata("a/new.jpg")), 0), events.ContentChanged()),
        (READY, commands.ReportDirectoryUnobservable(diagnostic("unobservable", "a"), 0), None),
        (READY, commands.ReportLightPassEnded(0, "t"), None),
    ],
)
def test_listeners_hear_what_kind_of_change_happened(
    history: tuple[commands.KnowledgeCommand, ...], message: commands.KnowledgeCommand, change: events.IndexChange | None
) -> None:
    base = KnowledgeBase()
    for earlier in history:
        base.handle(earlier)
    calls: list[events.IndexChange] = []
    base.subscribe(calls.append)
    base.handle(message)
    assert calls == ([] if change is None else [change])


def test_readme_examples_match_status_responses() -> None:
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text()
    blocks = [block.split("```", 1)[0] for block in readme.split("```json\n")[1:]]
    states = next(block for block in blocks if block.startswith('{"name": "scanning"}'))
    examples = [json.loads(line) for line in states.splitlines()]
    v, later = "2026-01-01T00:00:00+00:00", "2026-01-01T00:04:30+00:00"
    produced = []
    for state in (Scanning(), Reconciling(v, later), Ready(v, later), Degraded(later, ()), Error((diagnostic("failure"),))):
        knowledge = RootKnowledge()
        knowledge.state = state
        produced.append(knowledge.status()["state"])
    assert examples == produced
    base = KnowledgeBase()
    for record in (metadata("a.jpg", 10), metadata("b.jpg", 20), metadata("c.mp4", 100), metadata("d.json", 5)):
        base.handle(observed(record))
    base.handle(commands.ReportPassCompleted(0, v))
    assert json.loads(next(block for block in blocks if '"by_kind"' in block)) == base.stats()
