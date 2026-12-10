# Tasks

## 1. Export

- [x] 1.1 Add the OpenTelemetry dependencies and `media_server/telemetry.py`; start it in `main` and stop it at the end of the lifespan. Verify with `uv run pytest tests/test_telemetry.py`.

## 2. Instrumentation

- [x] 2.1 Instrument tool calls, mutations, index passes, rename candidates and exiftool, and add the index gauges. Verify span names, outcomes, parents and path-free metrics in `tests/test_telemetry.py`.
- [x] 2.2 Log the end of tool calls, index passes and rename-candidate computations inside their spans. Verify the trace IDs of the exported records in `tests/test_telemetry.py`.

## 3. Dashboard and documentation

- [x] 3.1 Add the `telemetry` service to the dev environment and document telemetry in the READMEs.

## 4. Verification

- [x] 4.1 Run ruff, mypy and the full test suite.
- [x] 4.2 Run the server over HTTP against a local OTLP receiver: all three signals arrive, SIGTERM flushes, and an unreachable endpoint does not disturb tools or shutdown.
- [ ] 4.3 On the host, rebuild `media-mcp`, start `telemetry`, and see a tool call appear at `http://localhost:18888`.
