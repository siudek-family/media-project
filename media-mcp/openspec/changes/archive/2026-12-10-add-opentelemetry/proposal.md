# Proposal

## Why

The media server runs in its own container, and stderr is the only view into it. Nothing shows which tools are called, how long they take, or what the index and exiftool do in the background.

## What Changes

- Export OpenTelemetry traces, logs and metrics over OTLP/HTTP when `OTEL_EXPORTER_OTLP_ENDPOINT` is set; otherwise behave as before.
- Add spans and metrics for tool calls, index passes, rename-candidate computations and exiftool reads.
- Add a `telemetry` container with the Aspire Dashboard to the dev environment, showing the data live at `http://localhost:18888`.

## Capabilities

### New Capabilities

- `server-telemetry`: what the server exports, when, and how export affects its operation.

### Modified Capabilities

None. MCP tools, responses and the configuration file are unchanged.

## Impact

New module `media_server/telemetry.py`; instrumentation in the server, filesystem coordinator, rename candidates and exiftool client. New runtime dependencies: the OpenTelemetry SDK, OTLP/HTTP exporter and logging handler. The dev environment publishes its first host port, on loopback only.
