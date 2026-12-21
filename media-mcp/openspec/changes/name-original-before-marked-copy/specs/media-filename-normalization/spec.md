# Spec Delta

## ADDED Requirements

### Requirement: An original is named before its marked copy

When a file name ends its stem with a copy marker and another file in the folder has the same name without it, the proposal for the original SHALL be the plain name and the proposal for the copy SHALL take the next free `-N` suffix, whatever the order of their paths.

#### Scenario: Copy sorts before the original
- **WHEN** `2024/07/20240728_114232 1.heic` and `2024/07/20240728_114232.heic` are both captured at 2024-07-28 11:42:32
- **THEN** the original is proposed as `20240728-114232.heic`
- **AND** the copy is proposed as `20240728-114232-1.heic`
