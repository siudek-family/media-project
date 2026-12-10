import json
import logging
import os
import socket
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from mcp.client import Client
from opentelemetry import metrics, trace
from opentelemetry.sdk.logs import LoggerProvider, ReadableLogRecord
from opentelemetry.sdk.logs.export import InMemoryLogRecordExporter, SimpleLogRecordProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode

from media_server import server, telemetry
from media_server.exiftool import ExiftoolClient, ExiftoolUnavailable
from media_server.filesystem import MediaFileService
from media_server.media_filesystem_coordinator import MediaFilesystemCoordinator
from media_server.media_index import MediaIndexConfiguration
from media_server.media_root import MediaRoot
from media_server.rename_candidates import CandidateWorker, CaptureDateReader, _Quiet
from tests.media_fixtures import requires_exiftool, write_png

OTEL_VARIABLES = ("OTEL_EXPORTER_OTLP_ENDPOINT", "OTEL_SDK_DISABLED", "OTEL_SERVICE_NAME", "OTEL_RESOURCE_ATTRIBUTES")


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(scope="module")
def recorders() -> tuple[InMemorySpanExporter, InMemoryMetricReader]:
    """The process-wide providers can be set only once, so these in-memory ones stay for the rest of the test run."""
    spans, reader = InMemorySpanExporter(), InMemoryMetricReader()
    tracer_provider = TracerProvider(shutdown_on_exit=False)
    tracer_provider.add_span_processor(SimpleSpanProcessor(spans))
    trace.set_tracer_provider(tracer_provider)
    metrics.set_meter_provider(MeterProvider(metric_readers=[reader], shutdown_on_exit=False))
    return spans, reader


@pytest.fixture
def spans(recorders: tuple[InMemorySpanExporter, InMemoryMetricReader]) -> Iterator[InMemorySpanExporter]:
    recorders[0].clear()
    yield recorders[0]
    recorders[0].clear()


@pytest.fixture
def logs() -> Iterator[InMemoryLogRecordExporter]:
    """Records as the server's own log handler exports them, from INFO up."""
    exporter = InMemoryLogRecordExporter()
    provider = LoggerProvider(shutdown_on_exit=False)
    provider.add_log_record_processor(SimpleLogRecordProcessor(exporter))
    handler, target = telemetry._OtlpLogHandler(provider), logging.getLogger("media_server")
    level = target.level
    target.addHandler(handler)
    target.setLevel(logging.INFO)
    yield exporter
    target.setLevel(level)
    target.removeHandler(handler)


def logged(logs: InMemoryLogRecordExporter, start: str) -> list[ReadableLogRecord]:
    return [record for record in logs.get_finished_logs() if str(record.log_record.body).startswith(start)]


@pytest.fixture
def service(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> MediaFileService:
    root, catalog = tmp_path / "media", tmp_path / "catalog"
    root.mkdir()
    catalog.mkdir()
    (root / "photo.jpg").write_bytes(b"12345")
    service = MediaFileService(MediaRoot(root), catalog)
    service.index_configuration = MediaIndexConfiguration()
    monkeypatch.setattr(server, "media_service", service)
    for name in ("media_index", "rename_candidates", "capture_dates"):
        monkeypatch.setattr(server, name, None)
    return service


def named(spans: InMemorySpanExporter, name: str) -> list[ReadableSpan]:
    return [span for span in spans.get_finished_spans() if span.name == name]


def metric_points(reader: InMemoryMetricReader) -> dict[str, list]:
    data = reader.get_metrics_data()
    if data is None:
        return {}
    return {
        metric.name: list(metric.data.data_points)
        for resource in data.resource_metrics
        for scope in resource.scope_metrics
        for metric in scope.metrics
    }


@pytest.mark.parametrize(
    "variables",
    [{}, {"OTEL_EXPORTER_OTLP_ENDPOINT": " "}, {"OTEL_EXPORTER_OTLP_ENDPOINT": "http://localhost:1", "OTEL_SDK_DISABLED": "true"}],
)
def test_telemetry_stays_off(variables: dict[str, str], monkeypatch: pytest.MonkeyPatch) -> None:
    for name in OTEL_VARIABLES:
        monkeypatch.delenv(name, raising=False)
    for name, value in variables.items():
        monkeypatch.setenv(name, value)
    handlers = list(logging.getLogger().handlers)

    telemetry.start_telemetry()

    assert telemetry._telemetry == telemetry.TelemetryOff()
    assert logging.getLogger().handlers == handlers
    telemetry.stop_telemetry()


def test_unreachable_endpoint_does_not_delay_shutdown(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in OTEL_VARIABLES:
        monkeypatch.delenv(name, raising=False)
    # A listener that never answers keeps an export waiting for its full timeout.
    with socket.create_server(("127.0.0.1", 0)) as silent:
        monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", f"http://127.0.0.1:{silent.getsockname()[1]}")
        active = telemetry.create_telemetry()
        assert isinstance(active, telemetry.TelemetryOn)
        assert active.tracer_provider.resource.attributes["service.name"] == "media-mcp"
        active.tracer_provider.get_tracer("test").start_span("pending").end()

        started = time.monotonic()
        telemetry.shut_down(active, 0.3)
        assert time.monotonic() - started < 2


def test_exporter_log_records_are_not_exported(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://127.0.0.1:1")
    monkeypatch.delenv("OTEL_SDK_DISABLED", raising=False)
    active = telemetry.create_telemetry()
    assert isinstance(active, telemetry.TelemetryOn)

    def exported(name: str) -> bool:
        return bool(active.log_handler.filter(logging.LogRecord(name, logging.ERROR, __file__, 1, "message", None, None)))

    assert exported("media_server.filesystem")
    assert not exported("opentelemetry.exporter.otlp") and not exported("urllib3.connectionpool")
    telemetry.shut_down(active, 0.3)


@pytest.mark.anyio
async def test_move_span_names_the_file_and_the_folder(spans: InMemorySpanExporter, service: MediaFileService, tmp_path: Path) -> None:
    (tmp_path / "media" / "2001/02").mkdir(parents=True)
    async with Client(server.mcp) as client:
        arguments = {"source_path": "photo.jpg", "destination_folder": "2001/02"}
        assert not (await client.call_tool("move_media_file", arguments)).is_error

    [move] = [span for span in named(spans, "tools/call move_media_file") if span.kind is trace.SpanKind.SERVER]
    assert {key: value for key, value in move.attributes.items() if key.startswith("media.")} == {
        "media.source_path": "photo.jpg",
        "media.destination_folder": "2001/02",
    }


@pytest.mark.anyio
async def test_tool_calls_are_traced_and_timed(
    recorders: tuple[InMemorySpanExporter, InMemoryMetricReader], spans: InMemorySpanExporter, service: MediaFileService
) -> None:
    async with Client(server.mcp) as client:
        assert not (await client.call_tool("get_file_info", {"relative_path": "photo.jpg"})).is_error
        assert (await client.call_tool("get_file_info", {"relative_path": "missing.jpg"})).is_error
        moved = {"source_path": "photo.jpg", "destination_path": "renamed.jpg"}
        assert not (await client.call_tool("rename_media_file", moved)).is_error
        points = metric_points(recorders[1])

    # The in-process client traces its requests under the same name; only the server side is of interest.
    found, missing = [span for span in named(spans, "tools/call get_file_info") if span.kind is trace.SpanKind.SERVER]
    assert found.attributes["media.path"] == "photo.jpg" and found.status.status_code is not StatusCode.ERROR
    assert missing.attributes["media.path"] == "missing.jpg" and missing.status.status_code is StatusCode.ERROR
    [rename] = [span for span in named(spans, "tools/call rename_media_file") if span.kind is trace.SpanKind.SERVER]
    assert (rename.attributes["media.source_path"], rename.attributes["media.destination_path"]) == ("photo.jpg", "renamed.jpg")
    [acknowledged] = named(spans, "index.acknowledge_mutation")
    assert acknowledged.parent.span_id == rename.context.span_id

    calls = [point.attributes for point in points["mcp.server.operation.duration"]]
    assert {"mcp.method.name": "tools/call", "gen_ai.tool.name": "get_file_info"} in calls
    assert {"mcp.method.name": "tools/call", "gen_ai.tool.name": "get_file_info", "error.type": "ToolError"} in calls
    assert [point.value for point in points["media.index.files"]] == [1]
    assert [point.value for point in points["media.index.size"]] == [5]
    attributes = json.dumps([dict(point.attributes) for group in points.values() for point in group])
    assert ".jpg" not in attributes


@pytest.mark.anyio
async def test_tool_call_logs_belong_to_its_trace(
    spans: InMemorySpanExporter, logs: InMemoryLogRecordExporter, service: MediaFileService
) -> None:
    async with Client(server.mcp) as client:
        await client.call_tool("get_file_info", {"relative_path": "photo.jpg"})
        await client.call_tool("get_file_info", {"relative_path": "missing.jpg"})

    found, missing = [span for span in named(spans, "tools/call get_file_info") if span.kind is trace.SpanKind.SERVER]
    completed, failed = logged(logs, "Tool get_file_info")
    assert (completed.log_record.severity_text, completed.log_record.span_id) == ("INFO", found.context.span_id)
    assert completed.log_record.trace_id == found.context.trace_id
    assert (failed.log_record.severity_text, failed.log_record.span_id) == ("WARN", missing.context.span_id)


def test_index_pass_logs_skip_light_passes_without_changes(
    spans: InMemorySpanExporter, logs: InMemoryLogRecordExporter, service: MediaFileService, tmp_path: Path
) -> None:
    coordinator = MediaFilesystemCoordinator(service, MediaIndexConfiguration())
    coordinator._scan()
    coordinator._light()
    assert len(logged(logs, "Index full pass completed")) == 1 and not logged(logs, "Index light pass")

    (tmp_path / "media" / "new.jpg").write_bytes(b"1")
    os.utime(tmp_path / "media", ns=(1, 1))  # A directory time the index has not seen, whatever the clock's resolution.
    coordinator._light()
    [record] = logged(logs, "Index light pass completed")
    assert record.log_record.span_id == named(spans, "index.light_pass")[-1].context.span_id


def test_index_passes_are_traced(spans: InMemorySpanExporter, service: MediaFileService, monkeypatch: pytest.MonkeyPatch) -> None:
    coordinator = MediaFilesystemCoordinator(service, MediaIndexConfiguration())
    coordinator._scan()
    coordinator._light()

    def unavailable(start: str = "") -> Iterator[None]:
        raise OSError("gone")
        yield

    monkeypatch.setattr(service, "walk_index", unavailable)
    coordinator._scan()
    coordinator._stop.set()
    coordinator._light()

    full, failed = named(spans, "index.full_pass")
    assert full.attributes["media.index.pass.outcome"] == "completed" and full.attributes["media.index.pass.files"] == 1
    assert failed.attributes["media.index.pass.outcome"] == "failed" and failed.status.status_code is StatusCode.ERROR
    assert [span.attributes["media.index.pass.outcome"] for span in named(spans, "index.light_pass")] == ["completed", "cancelled"]


def test_failed_exiftool_read_is_traced(spans: InMemorySpanExporter, tmp_path: Path) -> None:
    with pytest.raises(ExiftoolUnavailable):
        ExiftoolClient(str(tmp_path / "missing")).read_tags([tmp_path / "photo.jpg"])

    [read] = named(spans, "exiftool.read_tags")
    assert read.attributes["media.exiftool.files_requested"] == 1 and read.status.status_code is StatusCode.ERROR


@requires_exiftool
def test_candidate_computation_contains_its_exiftool_reads(
    spans: InMemorySpanExporter, logs: InMemoryLogRecordExporter, service: MediaFileService, tmp_path: Path
) -> None:
    folder = tmp_path / "media" / "2020" / "05"
    folder.mkdir(parents=True)
    write_png(folder / "picture.png", EXIF_DateTimeOriginal="2020:05:01 12:00:00")
    coordinator = MediaFilesystemCoordinator(service, MediaIndexConfiguration())
    exiftool = ExiftoolClient()
    worker = CandidateWorker(coordinator.view, CaptureDateReader(service, exiftool, service.timezone))
    worker._compute()  # Before the first full pass has ended: provisional.
    [provisional] = named(spans, "rename_candidates.compute")
    assert provisional.attributes["media.rename_candidates.outcome"] == "partial"
    assert not logged(logs, "Rename candidates computed")
    spans.clear()

    try:
        coordinator._scan()
        worker._debounce = _Quiet()  # As the worker thread does before computing; a pending change would abandon the walk.
        worker._compute()
    finally:
        exiftool.close()

    [computed] = named(spans, "rename_candidates.compute")
    [read] = named(spans, "exiftool.read_tags")
    assert computed.attributes["media.rename_candidates.outcome"] == "ready"
    [record] = logged(logs, "Rename candidates computed for 2 files")
    assert record.log_record.span_id == computed.context.span_id
    assert read.parent.span_id == computed.context.span_id and read.attributes["media.exiftool.files_read"] == 1
