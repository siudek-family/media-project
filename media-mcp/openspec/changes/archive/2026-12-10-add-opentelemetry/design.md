# Design

## Context

The MCP SDK already opens a span for every request through `opentelemetry-api`, but without an SDK and exporter those spans go nowhere. The `dev` container has no Docker access and must not gain access to the media library.

## Decisions

### D1: Standard environment variables only

The presence of `OTEL_EXPORTER_OTLP_ENDPOINT` turns telemetry on and other `OTEL_*` variables tune it. `config.json` describes the library and gains no keys. Stdio use, tests and CI stay free of exports.

### D2: OTLP over HTTP

HTTP avoids the large `grpcio` dependency, and the dashboard accepts both.

### D3: Reuse the SDK's request span

Tools add path attributes to the span the MCP SDK opened instead of nesting another. Synchronous tools run on worker threads that inherit the context, so the attributes and child spans attach correctly.

### D4: Flush in the lifespan, within 3 seconds

uvicorn re-raises SIGTERM after a graceful shutdown, so `atexit` hooks do not run. The providers are shut down at the end of the lifespan, after the workers have stopped. They run on daemon threads with a common deadline because the SDK's timeouts do not bound an export in progress.

### D5: Paths in spans and logs, never in metrics

Seeing which file a call concerned is the point of a trace, and the logs already name paths. As a metric attribute each path would create a time series.

### D6: Aspire Dashboard without login

It shows all three signals live from one small container. Data is held in memory, which suits diagnostics. Login is off for convenience, so the port is published on loopback only; programs in `dev` can read the telemetry, including relative paths, but not the library.

## Risks

- The OpenTelemetry logging handler package is still a beta; `uv.lock` pins the tested version.
- While the dashboard is down, stderr gets an error for each batch that is given up on. Retries are not logged.
