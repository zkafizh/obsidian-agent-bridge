---
name: example-csv-cleaner
description: Check a synthetic CSV for empty cells and duplicate rows. Use when asked to clean example tabular data.
license: MIT
---

# Example CSV cleaner (synthetic demo skill)

Original demonstration skill for obsidian-agent-bridge. It ships with the
repository under MIT and contains no third-party code.

## When to use

The user asks for a quality check on a small synthetic CSV.

## Procedure

1. Read `references/checks.md` for the two checks and their limits.
2. Report: row count (excluding header), empty-cell locations, duplicate rows.
3. Never modify the source file unless the user explicitly asks.
