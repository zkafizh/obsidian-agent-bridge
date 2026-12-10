#!/usr/bin/env python3
"""Generate a shared-skills index and manifest from a canonical skills root.

Scans <skills-root>/<name>/SKILL.md for every skill directory, validates the
frontmatter (name must equal the directory name, description required),
hashes each SKILL.md (following symlinks without copying targets), and
writes:

- an index SKILL.md with one trigger line per skill (the lightweight,
  register-once discovery file), and
- a manifest.json recording directory, entry, sibling resources, license
  files, and the entry SHA-256.

Stdlib only. Refuses to overwrite existing outputs implicitly damaged by a
partial run: outputs are written atomically via same-directory temp files
with os.replace (index/manifest are regenerable artifacts, unlike
checkpoints, so replacement rather than no-overwrite is correct here).
"""

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path

LICENSE_PREFIXES = ("license", "notice", "copying")


def frontmatter(path: Path):
    text = path.read_text(encoding="utf-8", errors="replace")
    if not text.startswith("---"):
        return None
    end = text.find("\n---", 3)
    if end < 0:
        return None
    block = text[3:end]
    data = {}
    current = None
    for line in block.splitlines():
        m = re.match(r"^([A-Za-z_-]+):\s*(.*)$", line)
        if m and line[:1] not in (" ", "\t"):
            current = m.group(1)
            value = m.group(2).strip()
            data[current] = "" if value in (">", ">-", "|", "|-") else value
        elif current and line[:1] in (" ", "\t"):
            data[current] = (data[current] + " " + line.strip()).strip()
    return data


def trigger_for(name, description, triggers):
    if name in triggers:
        return triggers[name]
    text = re.split(r"[.!?;]", description, maxsplit=1)[0]
    words = [w for w in re.split(r"\s+", text.strip()) if w]
    phrase = " ".join(words[:6]).strip(" ,:")
    return (phrase or name).lower()


def atomic_write(path: Path, payload: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".build-index-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def scan(root: Path, triggers):
    entries = []
    problems = []
    for directory in sorted(p for p in root.iterdir() if p.is_dir()):
        name = directory.name
        skill_file = directory / "SKILL.md"
        if not skill_file.exists():
            problems.append(f"{name}: missing SKILL.md")
            continue
        fm = frontmatter(skill_file)
        if fm is None:
            problems.append(f"{name}: missing or unterminated frontmatter")
            continue
        if fm.get("name") != name:
            problems.append(f"{name}: frontmatter name does not match directory name")
            continue
        if not fm.get("description"):
            problems.append(f"{name}: frontmatter description is required")
            continue
        digest = hashlib.sha256(skill_file.read_bytes()).hexdigest()
        resources, license_files = [], []
        for child in sorted(directory.iterdir(), key=lambda p: p.name):
            if child.name == "SKILL.md":
                continue
            if child.name.lower().startswith(LICENSE_PREFIXES):
                license_files.append(child.name)
            else:
                resources.append(child.name)
        entry = {
            "directory": name,
            "entry": "SKILL.md",
            "resources": resources,
            "licenseFiles": license_files,
            "entrySha256": digest,
            "trigger": trigger_for(name, fm["description"], triggers),
        }
        if directory.is_symlink():
            entry["linkedTarget"] = os.readlink(directory)
        entries.append(entry)
    return entries, problems


def render_index(entries, canonical_root):
    lines = [
        "---",
        "name: shared-skills-index",
        "description: Index of the canonical shared skills. Use when a task may "
        "match an installed skill; read its SKILL.md only when needed.",
        "---",
        "",
        "# Shared skills index",
        "",
        f"Canonical skills: `{canonical_root}/<name>/SKILL.md`. Only this index "
        "is registered; skill bodies load on demand. Read the matching SKILL.md "
        "with your file-read tool, then resolve `references/`, `scripts/`, and "
        "`assets/` beside it. Linked entries resolve in place.",
        "",
    ]
    for entry in entries:
        lines.append(f"- {entry['directory']}: {entry['trigger']}")
    return ("\n".join(lines) + "\n").encode("utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skills-root", required=True, help="Canonical skills directory")
    parser.add_argument("--index-out", required=True, help="Index SKILL.md output path")
    parser.add_argument("--manifest-out", required=True, help="Manifest JSON output path")
    parser.add_argument("--canonical-root", help="Path label recorded in outputs (default: --skills-root as given)")
    parser.add_argument("--triggers", help="JSON object mapping skill name -> trigger phrase")
    parser.add_argument("--vault-root", help="Vault root that must NOT contain the skills root")
    args = parser.parse_args(argv)

    root = Path(args.skills_root)
    if not root.is_dir():
        print(f"build_index: skills root not found: {root}", file=sys.stderr)
        return 1
    resolved_root = root.resolve()
    if args.vault_root:
        vault = Path(args.vault_root).resolve()
        if resolved_root == vault or resolved_root.is_relative_to(vault):
            print("build_index: refusing to index a skills root inside the vault", file=sys.stderr)
            return 1
    for child in root.iterdir():
        if child.is_symlink():
            try:
                target = child.resolve()
            except OSError:
                print(f"build_index: unresolvable link: {child.name}", file=sys.stderr)
                return 1
            if args.vault_root and target.is_relative_to(Path(args.vault_root).resolve()):
                print(f"build_index: refusing out-of-tree link into the vault: {child.name}", file=sys.stderr)
                return 1
    triggers = {}
    if args.triggers:
        try:
            loaded = json.loads(Path(args.triggers).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            print("build_index: triggers file is not valid JSON", file=sys.stderr)
            return 1
        if not isinstance(loaded, dict) or any(not isinstance(v, str) for v in loaded.values()):
            print("build_index: triggers must be a JSON object of name -> phrase", file=sys.stderr)
            return 1
        triggers = loaded
    entries, problems = scan(root, triggers)
    if problems:
        for problem in problems:
            print(f"build_index: {problem}", file=sys.stderr)
        return 1
    if not entries:
        print("build_index: no valid skills found", file=sys.stderr)
        return 1

    canonical_root = (args.canonical_root or args.skills_root).rstrip("/")
    atomic_write(Path(args.index_out), render_index(entries, canonical_root))
    manifest = {
        "schemaVersion": 1,
        "canonicalRoot": canonical_root,
        "generator": "skills/tools/build_index.py",
        "skills": [
            {k: v for k, v in e.items() if k != "trigger"} for e in entries
        ],
    }
    payload = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    atomic_write(Path(args.manifest_out), payload)
    print(json.dumps({"skills": len(entries), "index": args.index_out, "manifest": args.manifest_out}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
