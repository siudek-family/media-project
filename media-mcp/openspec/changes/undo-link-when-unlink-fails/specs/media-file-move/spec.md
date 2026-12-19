## ADDED Requirements

### Requirement: A failed move leaves the file under one name

When a move or rename places the file under its new name but cannot then remove the old name, it SHALL remove the new name again and fail with an error saying that the file may be in use and to try again. When the new name cannot be removed either, it SHALL fail with an error that names the old name as the one to remove by hand.

#### Scenario: Old name cannot be removed
- **WHEN** a client renames `2021/05/20210520_115351.jpg` to `2021/05/20210520-115352.jpg` and removing the old name fails
- **THEN** the rename fails with an error saying to try again
- **AND** the file is only at `2021/05/20210520_115351.jpg`

#### Scenario: Neither name can be removed
- **WHEN** removing the old name and then the new name both fail
- **THEN** the rename fails with an error saying to remove `20210520_115351.jpg` by hand
