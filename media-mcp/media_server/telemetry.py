"""OpenTelemetry export of traces, logs and metrics over OTLP/HTTP, and the server's own spans and instruments.

Nothing is exported unless OTEL_EXPORTER_OTLP_ENDPOINT is set. Without it the OpenTelemetry API is a no-op, so the
instrumentation below costs next to nothing. All other settings are the standard OTEL_* environment variables.

Spans and logs may name media-relative paths. Metric attributes never do: every path would become a time series.
"""

import logging
import os
import threading
import time
from collections.abc import Callable, Generator, Iterable
from contextlib import contextmanager
from dataclasses import dataclass
from importlib.metadata import version
from typing import Literal

from opentelemetry import metrics, trace
from opentelemetry.exporter.otlp.proto.http.log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.logging.handler import LoggingHandler
from opentelemetry.logs import set_logger_provider
from opentelemetry.sdk.logs import LoggerProvider
from opentelemetry.sdk.logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import StatusCode

logger = logging.getLogger(__name__)

SERVICE_NAME = "media-mcp"
SHUTDOWN_TIMEOUT_SECONDS = 3.0
# The SDK's default buckets assume milliseconds. These are the MCP semantic convention's, extended for long index passes.
DURATION_BUCKETS = (0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0, 60.0, 120.0, 300.0, 600.0, 1800.0)


@dataclass(frozen=True)
class TelemetryOff:
    """No OTLP endpoint is configured, or the SDK is disabled; nothing leaves the process."""


@dataclass(frozen=True)
class TelemetryOn:
    """Providers exporting to the configured endpoint, and the root logger handler that feeds the log provider."""

    tracer_provider: TracerProvider
    meter_provider: MeterProvider
    logger_provider: LoggerProvider
    log_handler: logging.Handler


type Telemetry = TelemetryOff | TelemetryOn


class _OtlpLogHandler(LoggingHandler):
    """Exports log records except the exporter's own: a failed export must not cause the next one."""

    def __init__(self, logger_provider: LoggerProvider) -> None:
        super().__init__(logger_provider=logger_provider)
        self.addFilter(lambda record: record.name.partition(".")[0] not in ("opentelemetry", "urllib3"))

    def flush(self) -> None:
        """stop_telemetry flushes within a time limit; logging's exit hook would start another, unbounded flush."""


def create_telemetry() -> Telemetry:
    """Build the providers the environment asks for, without installing them."""
    endpoint = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT", "").strip()
    disabled = os.environ.get("OTEL_SDK_DISABLED", "").strip().lower() == "true"
    if not endpoint or disabled:
        return TelemetryOff()
    service_name = os.environ.get("OTEL_SERVICE_NAME", "").strip() or SERVICE_NAME
    resource = Resource.create({"service.name": service_name, "service.version": version("media-mcp")})
    # Exit hooks stay off: they wait up to 30 seconds for an unreachable endpoint; stop_telemetry is bounded.
    tracer_provider = TracerProvider(resource=resource, shutdown_on_exit=False)
    tracer_provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    reader = PeriodicExportingMetricReader(OTLPMetricExporter())
    meter_provider = MeterProvider(metric_readers=[reader], resource=resource, shutdown_on_exit=False)
    logger_provider = LoggerProvider(resource=resource, shutdown_on_exit=False)
    logger_provider.add_log_record_processor(BatchLogRecordProcessor(OTLPLogExporter()))
    return TelemetryOn(tracer_provider, meter_provider, logger_provider, _OtlpLogHandler(logger_provider))


_telemetry: Telemetry = TelemetryOff()


def start_telemetry() -> None:
    """Install the providers process-wide and export log records next to the existing stderr output."""
    global _telemetry
    _telemetry = create_telemetry()
    match _telemetry:
        case TelemetryOff():
            pass
        case TelemetryOn(tracer_provider, meter_provider, logger_provider, log_handler):
            trace.set_tracer_provider(tracer_provider)
            metrics.set_meter_provider(meter_provider)
            set_logger_provider(logger_provider)
            logging.getLogger().addHandler(log_handler)
            # While the endpoint is down, log each batch that is given up on, not every retry.
            logging.getLogger("opentelemetry.exporter").setLevel(logging.ERROR)


def stop_telemetry(timeout_seconds: float = SHUTDOWN_TIMEOUT_SECONDS) -> None:
    """Send what is still buffered, giving up after the timeout so that an unreachable endpoint cannot delay exit."""
    global _telemetry
    telemetry, _telemetry = _telemetry, TelemetryOff()
    shut_down(telemetry, timeout_seconds)


def shut_down(telemetry: Telemetry, timeout_seconds: float) -> None:
    """Shut the providers down in parallel on daemon threads; the SDK's own timeouts do not bound a running export."""
    match telemetry:
        case TelemetryOff():
            return
        case TelemetryOn(tracer_provider, meter_provider, logger_provider, log_handler):
            logging.getLogger().removeHandler(log_handler)
            shutdowns: tuple[Callable[[], object], ...] = (tracer_provider.shutdown, meter_provider.shutdown, logger_provider.shutdown)
    threads = [threading.Thread(target=shutdown, name="telemetry-shutdown", daemon=True) for shutdown in shutdowns]
    deadline = time.monotonic() + timeout_seconds
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(max(deadline - time.monotonic(), 0))


# Proxies: they start recording once start_telemetry installs the providers.
_tracer = trace.get_tracer("media_server")
_meter = metrics.get_meter("media_server")

_tool_duration = _meter.create_histogram(
    "mcp.server.operation.duration", "s", "Duration of MCP tool calls.", explicit_bucket_boundaries_advisory=DURATION_BUCKETS
)
_pass_duration = _meter.create_histogram(
    "media.index.pass.duration", "s", "Duration of full and light index passes.", explicit_bucket_boundaries_advisory=DURATION_BUCKETS
)
_exiftool_duration = _meter.create_histogram(
    "media.exiftool.duration", "s", "Duration of exiftool batch reads.", explicit_bucket_boundaries_advisory=DURATION_BUCKETS
)


def observe_index(totals: Callable[[], tuple[int, int] | None]) -> None:
    """Report the index's file and byte totals with every metric export; totals answers None while no index runs."""

    def files(_options: metrics.CallbackOptions) -> Iterable[metrics.Observation]:
        current = totals()
        return [] if current is None else [metrics.Observation(current[0])]

    def size(_options: metrics.CallbackOptions) -> Iterable[metrics.Observation]:
        current = totals()
        return [] if current is None else [metrics.Observation(current[1])]

    _meter.create_observable_gauge("media.index.files", [files], "{file}", "Files in the in-memory index.")
    _meter.create_observable_gauge("media.index.size", [size], "By", "Total size of the files in the in-memory index.")


def note_paths(**paths: str) -> None:
    """Name the media-relative paths a tool call works on in the span the MCP SDK opened for it, as media.<keyword>."""
    trace.get_current_span().set_attributes({f"media.{key}": path for key, path in paths.items()})


@contextmanager
def span(name: str) -> Generator[trace.Span]:
    """A span of the server's own work; an escaping exception marks it failed."""
    with _tracer.start_as_current_span(name) as current:
        yield current


@contextmanager
def _timed(histogram: metrics.Histogram, attributes: dict[str, str]) -> Generator[None]:
    """Record the block's duration, with error.type when an exception escapes it."""
    started = time.monotonic()
    try:
        yield
    except BaseException as error:
        attributes = {**attributes, "error.type": type(error).__qualname__}
        raise
    finally:
        histogram.record(time.monotonic() - started, attributes)


@contextmanager
def tool_call(name: str) -> Generator[None]:
    """Time and log one tool call. Its span already exists: the MCP SDK opens one for every request."""
    started = time.monotonic()
    try:
        with _timed(_tool_duration, {"mcp.method.name": "tools/call", "gen_ai.tool.name": name}):
            yield
    except Exception as error:
        logger.warning("Tool %s failed after %.2f s: %s", name, time.monotonic() - started, error)
        raise
    logger.info("Tool %s completed in %.2f s", name, time.monotonic() - started)


@contextmanager
def exiftool_read(requested: int) -> Generator[trace.Span]:
    """Trace and time one exiftool batch."""
    with span("exiftool.read_tags") as current, _timed(_exiftool_duration, {}):
        current.set_attribute("media.exiftool.files_requested", requested)
        yield current


type PassKind = Literal["full", "light"]
type PassOutcome = Literal["completed", "incomplete", "failed", "cancelled"]


@dataclass
class PassReport:
    """What an index pass did, filled in while it runs; a pass that stops early stays cancelled.

    A full pass counts everything it walked; a light pass counts the directories it checked and the files it listed.
    """

    outcome: PassOutcome = "cancelled"
    files: int = 0
    directories: int = 0
    errors: int = 0


@contextmanager
def index_pass(kind: PassKind) -> Generator[PassReport]:
    """Trace, time and log one index pass from the report its caller fills in."""
    report = PassReport()
    started = time.monotonic()
    with span(f"index.{kind}_pass") as current:
        try:
            yield report
        except Exception:
            report.outcome = "failed"
            raise
        finally:
            current.set_attributes(
                {
                    "media.index.pass.outcome": report.outcome,
                    "media.index.pass.files": report.files,
                    "media.index.pass.directories": report.directories,
                    "media.index.pass.errors": report.errors,
                }
            )
            if report.outcome == "failed":
                current.set_status(StatusCode.ERROR)
            duration = time.monotonic() - started
            _pass_duration.record(duration, {"media.index.pass.kind": kind, "media.index.pass.outcome": report.outcome})
            # Light passes run often and mostly find nothing; those would drown the other messages.
            if kind == "full" or report.files or report.errors or report.outcome == "failed":
                message = "Index %s pass %s in %.2f s: %d files, %d directories, %d errors"
                logger.info(message, kind, report.outcome, duration, report.files, report.directories, report.errors)
