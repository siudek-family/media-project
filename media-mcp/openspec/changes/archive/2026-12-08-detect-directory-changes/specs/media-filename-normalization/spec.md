# Spec Delta

## MODIFIED Requirements

### Requirement: Candidate lists follow index changes

The lists SHALL be recomputed after each full index pass, after each light pass that changes the index, and after index changes applied from MCP mutations. Metadata reading SHALL NOT delay index traversal.

#### Scenario: Renamed file leaves the list
- **WHEN** a listed candidate is renamed to its proposed name and the index reflects the rename
- **THEN** a later response no longer lists it and the next qualifying file can take its place

#### Scenario: New file appears in the list
- **WHEN** a new qualifying file is added to a month folder and the index reflects it
- **THEN** a later response includes it if it falls within the first 10 in path order

#### Scenario: File found by a light pass
- **WHEN** a light pass adds a qualifying file to the index
- **THEN** the lists are recomputed after the index change settles, without waiting for a full pass
