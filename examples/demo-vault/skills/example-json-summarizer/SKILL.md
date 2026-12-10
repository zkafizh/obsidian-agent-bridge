---
name: example-json-summarizer
description: Summarize a synthetic JSON record into three bullet points. Use when asked to summarize example JSON data.
license: MIT
---

# Example JSON summarizer (synthetic demo skill)

Original demonstration skill for obsidian-agent-bridge. It ships with the
repository under MIT and contains no third-party code.

## When to use

The user asks for a short summary of a JSON object from the demo vault.

## Procedure

1. Read the JSON file the user names; never guess its location.
2. Read `references/record-fields.md` for the field meanings.
3. Answer with exactly three bullets: what it is, its status, its next step.
4. If a field is missing, say so instead of inventing a value.
