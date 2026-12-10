#!/usr/bin/env python3
"""Release scan gate: privacy/secret patterns over the release-eligible set.

Scans files selected by release-allowlist.txt (minus exclusions) and verifies
required public files exist, no binaries are eligible, and the internal audit
papers can never match the allowlist. Output is redacted (path + class +
count; never a value). Exit 0 clean, 1 findings, 2 gate misconfigured.

Generic by design: no personal names or machine identifiers are embedded, and
nothing is hidden from the scanner via string tricks.
"""

import argparse
import fnmatch
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
ALLOWLIST_NAME = "release-allowlist.txt"
REQUIRED = ["LICENSE", "THIRD-PARTY-NOTICES.md", "README.md", "SECURITY.md",
            "CONTRIBUTING.md", "CHANGELOG.md", ".gitignore"]

PATTERNS = {
    "abs_home_path": re.compile(r"[A-Za-z]:\\(?:Users|Documents and Settings)\\", re.I),
    "env_placeholder": re.compile(r"%USERPROFILE%|%LOCALAPPDATA%|\$env:USERPROFILE", re.I),
    "windows_sid": re.compile(r"S-1-5-21-[0-9-]+"),
    "token_shape": re.compile(
        r"\b(?:sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{16,}|github_pat_[A-Za-z0-9_]{20,}"
        r"|xox[baprs]-[A-Za-z0-9-]{12,}|AKIA[A-Z0-9]{16})\b"),
    "private_key_header": re.compile(r"BEGIN [^-\r\n]*PRIVATE KEY"),
    "jwt_shape": re.compile(r"\beyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"),
    "session_uuid": re.compile(
        r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b"),
    "hash64": re.compile(r"\b[0-9a-f]{64}\b"),
}
HASH64_EXEMPT = {"examples/demo-vault/Shared-Skills/manifest.json"}
BINARY_SUFFIXES = {".exe", ".dll", ".pyc", ".so", ".dylib", ".class", ".jar"}
INTERNAL_PAPERS = re.compile(r"^docs/")


def load_globs(root):
    globs, excluded = [], []
    for line in (root / ALLOWLIST_NAME).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("!"):
            excluded.append(line[1:])
        else:
            globs.append(line)
    return globs, excluded


def matches(rel, globs):
    return any(fnmatch.fnmatch(rel, g) or fnmatch.fnmatch(rel, g + "/**") for g in globs)


def eligible_files(root):
    globs, excluded = load_globs(root)
    result = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts or ".git" in path.parts:
            continue
        rel = path.relative_to(root).as_posix()
        if matches(rel, globs) and not matches(rel, excluded):
            result.append(rel)
    return result, globs, excluded


def scan(root):
    findings = []
    files, globs, excluded = eligible_files(root)
    for req in REQUIRED:
        if not (root / req).exists():
            findings.append((req, "required_file_missing", 1))
    for rel in files:
        path = root / rel
        if path.is_symlink():
            findings.append((rel, "symlink_in_release", 1))
            continue
        if path.suffix.lower() in BINARY_SUFFIXES:
            findings.append((rel, "binary_artifact", 1))
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for label, pat in PATTERNS.items():
            if label == "hash64" and rel in HASH64_EXEMPT:
                continue
            hits = len(pat.findall(text))
            if label == "env_placeholder":
                # Public docs may legitimately describe %USERPROFILE% as a
                # portable placeholder; only flag it alongside real paths.
                if not re.search(r"[A-Za-z]:\\", text):
                    continue
            if hits:
                findings.append((rel, label, hits))
    leaked = [rel for rel in files if INTERNAL_PAPERS.match(rel)]
    return files, findings, leaked


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=str(REPO), help="Tree to scan (release export directory)")
    parser.add_argument("--json-out", help="Write the redacted report to this path")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    if not (root / ALLOWLIST_NAME).exists():
        print("scan_gate: release-allowlist.txt missing", file=sys.stderr)
        return 2
    files, findings, leaked = scan(root)
    payload = {
        "root": str(root),
        "eligible_files": len(files),
        "findings": [f"{rel} :: {label} x{n}" for rel, label, n in findings],
        "internal_papers_eligible": leaked,
        "ok": not findings and not leaked,
    }
    text = json.dumps(payload, indent=2)
    print(text)
    if args.json_out:
        Path(args.json_out).write_text(text + "\n", encoding="utf-8")
    return 0 if payload["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
