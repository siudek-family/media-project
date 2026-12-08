---
description: "Use when creating or editing Python files in this repository. Requires making illegal states unrepresentable with unions of frozen dataclasses handled by exhaustive match statements."
applyTo: "**/*.py"
---

# Python typing: make illegal states unrepresentable

- Model alternatives as a union of frozen dataclasses, one class per state, each carrying only the fields valid in that state, instead of one class whose optional fields or flags must agree with each other.
- Do not use `None` for a field that only applies in some states; move the field to the states where it applies.
- `None` as the result of a lookup that finds nothing stays allowed.
- Name the union with a `type` alias and handle it with `match`, one `case` per member, so that mypy (error code `exhaustive-match`) reports an unhandled member.
- Apply this rule to new and edited code without refactoring unrelated code.
