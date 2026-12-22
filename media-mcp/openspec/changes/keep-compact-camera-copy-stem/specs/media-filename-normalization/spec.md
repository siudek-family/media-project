# Spec Delta

## ADDED Requirements

### Requirement: The copy marker after a matching compact camera name is left out

A stem that is `IMG` or `VID`, a day and time `yyyyMMddHHmmss` and a copy marker, a number of one or two digits without a leading zero after whitespace or in parentheses, SHALL be normalized with the stem `IMGyyyyMMddHHmmss` (or `VID`) and without the marker, when the day and time are from ten seconds before the capture time to three seconds after it. The name SHALL get the next free `-N` suffix next to the original. Otherwise the stem SHALL be judged as before.

#### Scenario: Copy next to a renamed original
- **WHEN** `2025/03/IMG20250329210112 1.jpg` was captured at 2025-03-29 21:01:12 and `2025/03/20250329-210112.IMG20250329210112.jpg` exists
- **THEN** its normalized name is `20250329-210112-1.IMG20250329210112.jpg`

#### Scenario: Time outside the window
- **WHEN** `2025/03/IMG20250329210101 1.jpg` was captured at 2025-03-29 21:01:12
- **THEN** its normalized name is `20250329-210112.IMG20250329210101_1.jpg`

#### Scenario: Counter with a leading zero
- **WHEN** `2025/03/IMG20250329210112 01.jpg` was captured at 2025-03-29 21:01:12
- **THEN** its normalized name is `20250329-210112.IMG20250329210112_01.jpg`
