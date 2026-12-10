---
name: example-meeting-notes
description: Turn synthetic meeting notes into dated action items. Use when asked to extract action items from example notes.
license: MIT
---

# Example meeting notes (synthetic demo skill)

Original demonstration skill for obsidian-agent-bridge. It ships with the
repository under MIT and contains no third-party code.

## When to use

The user provides synthetic meeting notes and wants action items.

## Procedure

1. Run `scripts/extract_actions.py <notes-file>` from this directory.
2. Report each action item with its owner and due date exactly as printed.
3. Lines the script could not parse are listed as unresolved; do not guess owners.
