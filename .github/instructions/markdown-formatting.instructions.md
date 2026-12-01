---
description: "Use when creating or editing Markdown files in this repository. Forbids hard-wrapping prose; renderers wrap long lines themselves."
applyTo: "**/*.md"
---

# Markdown formatting

- Do not hard-wrap prose. Write each paragraph, list item and table cell on a single line, however long; Markdown renderers and editors wrap long lines for display.
- Start a new line only where the structure requires it: headings, list items, table rows, blank lines between blocks, and fenced code blocks.
- Keep code blocks, tables and front matter exactly as they need to be; this rule applies to prose only.
- When editing a hard-wrapped paragraph, join its lines into one instead of re-wrapping it.
- Do not reflow generated files you do not own, such as OpenSpec skills under `.agents/skills/` or archived changes under `openspec/changes/archive/`.
