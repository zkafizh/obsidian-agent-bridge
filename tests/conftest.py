"""Shared test fixtures: temp-isolated synthetic vaults, stdlib only."""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
BRIDGE = REPO / "bridge" / "session_bridge.py"
BUILD_INDEX = REPO / "skills" / "tools" / "build_index.py"
VERIFY = REPO / "skills" / "tools" / "verify_workspace.py"
DEMO_SKILLS = REPO / "examples" / "demo-vault" / "skills"


def run_bridge(args, *, root=None, env_extra=None, stdin=None):
    """Run the bridge in a subprocess.

    Fixture convenience: save/export require an explicit vault root for
    custom sessions roots (C2). Fixtures use the canonical layout
    ``<base>/vault with spaces/Sessions``, so when the caller did not pass
    ``--vault-root`` (and no OAB_VAULT_ROOT is set) the vault is derived as
    the sessions root's parent. Fail-closed behaviour itself is tested with
    raw subprocess calls in tests/phase41, where no derivation happens.
    """
    cmd = [sys.executable, str(BRIDGE)]
    if root is not None:
        cmd += [args[0], "--root", str(root)] + list(args[1:])
    else:
        cmd += list(args)
    if len(cmd) > 2 and cmd[2] in ("save", "export") and "--vault-root" not in cmd and not (env_extra or {}).get("OAB_VAULT_ROOT"):
        try:
            sessions_root = Path(cmd[cmd.index("--root") + 1])
        except (ValueError, IndexError):
            sessions_root = None
        if sessions_root is not None:
            cmd += ["--vault-root", str(sessions_root.parent)]
    env = None
    if env_extra:
        import os
        env = dict(os.environ)
        env.update(env_extra)
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                          input=stdin, env=env)
    out = (proc.stdout or "").strip()
    err = (proc.stderr or "").strip()
    return proc.returncode, out, err


def make_sessions_root(base: Path, *, with_bridge_copy=False):
    sessions = base / "vault with spaces" / "Sessions"
    sessions.mkdir(parents=True)
    (sessions / "checkpoints").mkdir()
    (sessions / "transcripts").mkdir()
    if with_bridge_copy:
        shutil.copy2(BRIDGE, sessions / "session_bridge.py")
    return sessions


def base_record(**overrides):
    record = {
        "source_agent": "omp",
        "source_session_id": "test-session-1",
        "project": "Test Project",
        "working_directory": "vault:/",
        "summary": "Synthetic test summary.",
        "requirements": [],
        "decisions": [],
        "completed": ["Synthetic setup"],
        "pending": ["Synthetic check"],
        "modified_files": ["README.md"],
        "errors": [],
        "next_action": "Run the synthetic check.",
    }
    record.update(overrides)
    return record


def write_input(directory: Path, name: str, obj=None, raw=None):
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_text(raw if raw is not None else json.dumps(obj), encoding="utf-8")
    return path


def tempdir():
    return Path(tempfile.mkdtemp(prefix="oab-test-"))
