#!/usr/bin/env python3
"""Allowlist-driven release export.

Copies only files matched by release-allowlist.txt (minus !exclusions) into a
fresh output directory, then proves the exported set is exactly the eligible
set, rejects unsafe links/binaries, and runs the scan gate against the export
itself. Exits non-zero on any mismatch or finding. Never touches a git remote.
"""

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))
import scan_gate  # noqa: E402

BINARY_SUFFIXES = scan_gate.BINARY_SUFFIXES


def is_reparse(path):
    try:
        return path.lstat().st_file_attributes & 0x400  # FILE_ATTRIBUTE_REPARSE_POINT
    except AttributeError:
        return path.is_symlink()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, help="Empty/new export directory")
    args = parser.parse_args(argv)
    out = Path(args.out).resolve()
    if out.exists() and any(out.iterdir()):
        print("release_export: output directory must be empty", file=sys.stderr)
        return 2

    eligible, _, _ = scan_gate.eligible_files(REPO)
    if not eligible:
        print("release_export: allowlist matched nothing", file=sys.stderr)
        return 2

    copied = []
    for rel in eligible:
        src = REPO / rel
        if is_reparse(src):
            print(f"release_export: refusing link {rel}", file=sys.stderr)
            return 1
        if src.suffix.lower() in BINARY_SUFFIXES:
            print(f"release_export: refusing binary {rel}", file=sys.stderr)
            return 1
        dst = out / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        copied.append(rel)

    exported = sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file())
    if exported != sorted(eligible):
        missing = sorted(set(eligible) - set(exported))
        extra = sorted(set(exported) - set(eligible))
        print(json.dumps({"error": "export mismatch", "missing": missing, "extra": extra}), file=sys.stderr)
        return 1

    gate = subprocess.run([sys.executable, str(REPO / "tools" / "scan_gate.py"),
                           "--root", str(out)], capture_output=True, text=True, encoding="utf-8")
    report = json.loads(gate.stdout) if gate.stdout.strip() else {"ok": False, "findings": ["no gate output"]}
    summary = {"exported": len(exported), "gate_ok": report["ok"],
               "findings": report.get("findings", []), "out": str(out)}
    print(json.dumps(summary, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
