# Design

## Context

`MediaIndexReconciler` schedules full and light passes, reads through `FilesystemObserver`, and serializes index acknowledgments of MCP mutations with those passes. `KnowledgeBase.handle` delegates to `RootKnowledge`, which decides which events follow and applies them under the knowledge lock. The package currently re-exports both directions in one flat namespace. See [proposal.md](proposal.md) for the motivation.

## Goals / Non-Goals

**Goals:** Make the direction of each write-side message visible where it is constructed or matched. Keep state, freshness decisions, and stale-observation protection in `KnowledgeBase` and its `RootKnowledge` implementation.

**Non-Goals:** No new dispatcher, event stream, persistence, filesystem notification integration, or changes to lock ownership, worker scheduling, query methods, or listener semantics.

## Decisions

1. **Use qualified Python modules, not type affixes or subpackages.** Rename `knowledge/messages.py` to `knowledge/commands.py`, keep `knowledge/events.py`, and use `commands.*` and `events.*` at construction and pattern-match sites. Remove flat command and event type re-exports so callers use the module boundary. Name the input union `commands.KnowledgeCommand` and retain `events.KnowledgeEvent` as the output union; keep both exhaustively matched.
2. **Commands report what happened; events express what the knowledge decided.** For example, `commands.ReportFilesObserved` carries the same records and pass token as today's `FilesObserved`. The knowledge may return `events.FilesLearned`, `events.FilesUpdated`, or no event if nothing changes, such as when a newer mutation protects a path. Apply the same report naming to other filesystem observations and pass outcomes; leave already imperative names such as `AcknowledgeMutation` and `ForgetProtections` unchanged. The coordinator's private work and mutation queue and the knowledge's read methods are outside this command/event contract.
3. **Name the coordinator for its filesystem role.** Move `MediaIndexReconciler` to `media_filesystem_coordinator.py` as `MediaFilesystemCoordinator`. An observer name would imply only filesystem reads, already represented by `FilesystemObserver`. Keep reconciliation terminology for the actual operation and preserve existing index configuration and error messages.

## Risks / Trade-offs

- Missed imports or flat re-exports would leave two naming conventions in use. Migrate producers, consumers, and tests together and check for obsolete imports.
- Mechanical renames can hide an unintended change to event order, pass tokens, listener notification, or mutation recovery. Keep existing test assertions and use the knowledge, pass, and server tests to verify those behaviors.

## Migration Plan

Make the module and import changes together; no compatibility shims are needed for internal names. Rollback is a source revert with no data or configuration migration.
