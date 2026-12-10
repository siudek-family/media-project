# server-telemetry Specification

## Purpose

Lets an operator see what the server is doing and why it is slow or failing, through traces, metrics and logs that are exported only on request and never disturb the server.

## Requirements

### Requirement: Telemetry is exported only when configured

The server SHALL export traces, logs and metrics over OTLP/HTTP when `OTEL_EXPORTER_OTLP_ENDPOINT` is set to a non-blank value and `OTEL_SDK_DISABLED` is not `true`. Otherwise it SHALL export nothing. Logs SHALL continue to be written to stderr in both cases.

#### Scenario: No endpoint
- **WHEN** the server starts without `OTEL_EXPORTER_OTLP_ENDPOINT`
- **THEN** it sends no telemetry and behaves as it did without telemetry support

#### Scenario: SDK disabled
- **WHEN** the endpoint is set and `OTEL_SDK_DISABLED` is `true`
- **THEN** the server sends no telemetry

### Requirement: Server work is visible in traces and metrics

Every tool call SHALL be traced, marked as failed when the tool reports an error, and name the media-relative paths it was given. Index passes, rename-candidate computations and exiftool reads SHALL each be traced with their outcome or counts. Durations of tool calls, index passes and exiftool reads, and the number and total size of indexed files, SHALL be exported as metrics. Metric attributes SHALL NOT contain paths.

#### Scenario: Failed tool call
- **WHEN** `get_file_info` is called for a missing file
- **THEN** its span has an error status and the requested path, and its duration is recorded with an error type

#### Scenario: Background pass
- **WHEN** a full or light index pass ends
- **THEN** a span reports its outcome and its file, directory and error counts

### Requirement: Logs lead from a trace to what happened

The server SHALL log the end of every tool call, every full index pass and every successful rename-candidate computation within its span, so that the log record carries the trace ID. A failed tool call SHALL be logged as a warning with its reason. A light index pass SHALL be logged only when it listed files, met errors or failed.

#### Scenario: Failed tool call
- **WHEN** `get_file_info` is called for a missing file
- **THEN** a warning with the reason carries the trace ID of that call

#### Scenario: Light pass without changes
- **WHEN** a light pass finds nothing changed
- **THEN** it is traced but not logged

### Requirement: Telemetry does not disturb the server

An unreachable endpoint SHALL NOT change tool results or stop the server, and SHALL NOT delay shutdown by more than about 3 seconds. On a graceful shutdown the server SHALL try to send buffered telemetry.

#### Scenario: Endpoint unreachable
- **WHEN** the endpoint does not answer
- **THEN** tools and index passes work as usual

#### Scenario: Graceful shutdown
- **WHEN** the server receives SIGTERM while the endpoint is reachable
- **THEN** spans, logs and metrics recorded shortly before are exported before the process ends
