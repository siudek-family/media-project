# Repository instructions

Coding rules shared by Claude Code and GitHub Copilot live in `.github/instructions/*.instructions.md`. Copilot applies each file to the paths in its `applyTo` front matter; Claude Code loads them through the imports below and applies each to the same paths. To add a rule, create a new `.instructions.md` file there and import it here; do not write rules in this file.

@.github/instructions/python-formatting.instructions.md
@.github/instructions/markdown-formatting.instructions.md
@.github/instructions/python-typing.instructions.md
