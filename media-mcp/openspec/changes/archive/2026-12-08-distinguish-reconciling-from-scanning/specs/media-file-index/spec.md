## ADDED Requirements

### Requirement: Reconciliation keeps a verified root verified

A full pass of a root whose previous pass succeeded SHALL be reported as reconciling rather than scanning. While reconciling, the root SHALL remain verified and keep its last successful reconciliation time; verification SHALL change only when the pass ends.

#### Scenario: Reconciliation after a successful pass stays verified
- **WHEN** a full pass of a root starts while the root is ready after a successful pass
- **THEN** status reports the state as reconciling
- **AND** reports the root as verified and preserves the last successful reconciliation time until the pass ends

#### Scenario: Pass after incomplete coverage is reported as scanning
- **WHEN** a full pass of a root starts while the root's latest pass ended with degraded coverage
- **THEN** status reports the state as scanning and the root as unverified until a pass succeeds

#### Scenario: Reconciling pass succeeds
- **WHEN** a reconciling pass completes successfully
- **THEN** status reports the root as ready and verified with an updated last successful reconciliation time

#### Scenario: Reconciling pass does not succeed
- **WHEN** a reconciling pass encounters incomplete coverage or fails
- **THEN** status reports the root as degraded or error respectively and as unverified
- **AND** preserves the last successful reconciliation time

### Requirement: Reconciliation interval runs after each full cycle

The periodic reconciliation interval SHALL be measured from the end of the previous full cycle, so a cycle that takes longer than the interval is not followed immediately by another. Prompt reconciliations requested outside the periodic schedule SHALL NOT wait for the interval.

#### Scenario: Long pass is followed by an idle interval
- **WHEN** a full reconciliation cycle takes longer than the configured reconciliation interval and succeeds
- **THEN** status reports the root as ready and verified for the configured interval before the next periodic cycle begins

#### Scenario: Prompt reconciliation is not delayed by the interval
- **WHEN** a prompt reconciliation of a root is requested, for example after a notification overflow or an index failure following an MCP mutation
- **THEN** the root is reconciled without waiting for the periodic interval

## MODIFIED Requirements

### Requirement: Index status exposes completeness, freshness and live notification state

The server SHALL expose `get_media_index_status(root_id)` with the known record count, current activity, current-process verification state, whether live change notifications are active, last successful reconciliation time in this process, and explicit errors. Scanning, reconciling, verified idle, degraded, and error states SHALL be distinguishable. Status SHALL NOT disclose configured absolute host paths.

#### Scenario: Scanning is not reported as complete
- **WHEN** a discovery pass is incomplete and no pass has succeeded for the root in this process
- **THEN** status identifies the current activity and currently known count
- **AND** reports the root as unverified with no last successful reconciliation time

#### Scenario: Successful pass followed by an error
- **WHEN** a root completed an earlier pass but its latest pass fails
- **THEN** status preserves the last successful reconciliation time
- **AND** reports degraded current verification and the latest failure using root identifiers and relative paths rather than absolute host paths

#### Scenario: Live notification state is visible
- **WHEN** a client requests status for a root
- **THEN** the response states whether live change notifications are currently active for that root
