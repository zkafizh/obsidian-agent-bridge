#!/usr/bin/env python3
"""Extract synthetic action items: lines like '- [ ] Owner: task (by DATE)'."""
import re
import sys
from pathlib import Path

PATTERN = re.compile(r"^-\s+\[\s\]\s+([^:;.]+):\s+(.+?)\s+\(by\s+([^)]+)\)\s*$")


def main(argv):
    if len(argv) != 2:
        print("usage: extract_actions.py <notes-file>", file=sys.stderr)
        return 2
    unresolved = []
    for line in Path(argv[1]).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        m = PATTERN.match(line.strip())
        if m:
            owner, task, due = (g.strip() for g in m.groups())
            print(f"- {owner}: {task} (by {due})")
        elif line.strip().startswith("- [ ]"):
            unresolved.append(line.strip())
    for line in unresolved:
        print(f"unresolved: {line}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
