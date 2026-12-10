#!/usr/bin/env python3
"""Read-only portable workspace validation.

Checks that a vault matches the expected template layout, that a skills
manifest (schemaVersion 1, as produced by build_index.py) still matches the
canonical skills on disk (SHA-256 of SKILL.md, resources present), and that
an MCP manifest contains no credential-shaped fields. Prints a JSON summary
and exits non-zero on any failure. Never writes to the workspace.

This is the portable successor of the live setup's PowerShell
Verify-Workspace.ps1, reduced to the agent-independent core. Agent-specific
checks (installer signatures, live MCP probes) belong to adapters/Phase 3.
"""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

DEFAULT_NOTES = [
    "AGENTS.md",
    "Memory/Index.md",
    "Memory/Preferences.md",
    "Workflows/Agent-Handover.md",
    "Sessions/README.md",
]
CREDENTIAL_KEYS = re.compile(
    r"(api[_-]?key|apikey|secret|password|passwd|access[_-]?token|refresh[_-]?token|"
    r"auth[_-]?token|session[_-]?token|authorization|cookie|credential)",
    re.I,
)


def rel_unsafe(rel):
    parts = rel.replace("\\", "/").split("/")
    return any(p in ("", ".", "..") for p in parts) or re.search(r"[\\:<>'\"|?*]", rel)


def check_credential_keys(node, where, problems):
    if isinstance(node, dict):
        for key, value in node.items():
            if CREDENTIAL_KEYS.search(key) and value not in (None, "", False, "none"):
                problems.append(f"{where}: credential-shaped field '{key}' must not be stored in a manifest")
            check_credential_keys(value, where, problems)
    elif isinstance(node, list):
        for item in node:
            check_credential_keys(item, where, problems)


def load_json(path, label, problems):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        problems.append(f"{label}: not readable JSON (contents omitted)")
        return None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vault-root", required=True, help="Workspace/vault directory to validate")
    parser.add_argument("--skills-root", help="Canonical skills directory (required with --skills-manifest)")
    parser.add_argument("--skills-manifest", help="Skills manifest JSON (schemaVersion 1)")
    parser.add_argument("--mcp-manifest", help="MCP manifest JSON (schemaVersion 1)")
    parser.add_argument("--notes", help="Comma-separated required vault-relative notes (overrides default)")
    args = parser.parse_args(argv)

    vault = Path(args.vault_root)
    problems = []
    summary = {"vaultRoot": str(vault), "notes": 0, "skillEntriesVerified": 0,
               "skillResourcesVerified": 0, "mcpRecords": 0}

    notes = [n.strip() for n in args.notes.split(",")] if args.notes else DEFAULT_NOTES
    for rel in notes:
        if rel_unsafe(rel):
            problems.append(f"unsafe note path: {rel}")
            continue
        target = vault / rel
        if not target.is_file() or target.stat().st_size == 0:
            problems.append(f"missing or empty note: {rel}")
        else:
            summary["notes"] += 1

    if args.skills_manifest:
        if not args.skills_root:
            problems.append("--skills-root is required with --skills-manifest")
        else:
            skill_root = Path(args.skills_root)
            manifest = load_json(args.skills_manifest, "skills manifest", problems)
            if manifest is None:
                manifest = {}
            if manifest.get("schemaVersion") != 1:
                problems.append("skills manifest: unsupported schemaVersion")
            seen = set()
            for skill in manifest.get("skills", []):
                name = skill.get("directory", "")
                if name in seen or rel_unsafe(name):
                    problems.append(f"skills manifest: invalid or duplicate entry '{name}'")
                    continue
                seen.add(name)
                skill_file = skill_root / name / "SKILL.md"
                if not skill_file.is_file():
                    problems.append(f"skill entry missing: {name}")
                    continue
                digest = hashlib.sha256(skill_file.read_bytes()).hexdigest()
                if digest != skill.get("entrySha256", ""):
                    problems.append(f"skill digest changed: {name}")
                    continue
                summary["skillEntriesVerified"] += 1
                for field in ("resources", "licenseFiles"):
                    for rel in skill.get(field, []) or []:
                        if rel_unsafe(rel) or not (skill_root / name / rel).exists():
                            problems.append(f"skill resource missing: {name}/{rel}")
                        else:
                            summary["skillResourcesVerified"] += 1
            if not seen:
                problems.append("skills manifest is empty")

    if args.mcp_manifest:
        mcp = load_json(args.mcp_manifest, "mcp manifest", problems) or {}
        if mcp.get("schemaVersion") != 1:
            problems.append("mcp manifest: unsupported schemaVersion")
        names = set()
        for server in mcp.get("servers", []):
            name = server.get("name", "")
            if not name or name in names:
                problems.append(f"mcp manifest: invalid or duplicate server '{name}'")
            names.add(name)
        summary["mcpRecords"] = len(names)
        check_credential_keys(mcp, "mcp manifest", problems)

    summary["problems"] = problems
    summary["ok"] = not problems
    print(json.dumps(summary, indent=2))
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
