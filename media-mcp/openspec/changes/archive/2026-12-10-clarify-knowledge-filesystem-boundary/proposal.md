# Proposal

## Why

The index currently calls some inputs to `KnowledgeBase` facts and others commands, although both go through the same decision path. Naming that boundary explicitly will make it clear that the filesystem worker reports observations and `KnowledgeBase` decides what they mean for the index.

## What Changes

- Rename `MediaIndexReconciler` to `MediaFilesystemCoordinator` to reflect its responsibility for scheduling filesystem observations and coordinating index acknowledgment after file mutations.
- Put all inputs to the `KnowledgeBase` write interface in `knowledge.commands` and all resulting events in `knowledge.events`. Qualify concrete types by module, without `Cmd`, `Evt`, or `Evn` prefixes or suffixes.
- Name observation inputs as reports, such as `commands.ReportFilesObserved`, rather than as instructions to update indexed state. Preserve the existing decisions, events, and read-only query interface.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None. This is an internal refactor with no change to the media index specification.

## Impact

Affects internal Python module paths, imports, and types in the knowledge package, filesystem coordinator, server wiring, and tests. MCP tools, responses, configuration, and filesystem behavior remain unchanged.
