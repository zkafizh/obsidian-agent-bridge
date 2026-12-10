"""Phase 4.2 regression tests: C1 shared lock, C2 explicit vault containment.

Disposable fixtures only. C3 has its own tests in tests/test_suite_integrity.py.
Run: python -m unittest tests.phase42.test_final_remediation -v
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tests"))
from conftest import base_record, write_input  # noqa: E402

INSTALL = REPO / "install" / "Install.ps1"
UNINSTALL = REPO / "install" / "Uninstall.ps1"
BACKUP = REPO / "recovery" / "Backup-Vault.ps1"
COMMON = REPO / "recovery" / "Recovery.Common.ps1"
LOCKHOLD = REPO / "tests" / "phase41" / "lock_hold.ps1"
BRIDGE = REPO / "bridge" / "session_bridge.py"
POWERSHELL = shutil.which("powershell")


def ps(script, args, timeout=180):
    return subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                           "-File", str(script), *args],
                          capture_output=True, text=True, encoding="utf-8", timeout=timeout)


def make_env(tmp):
    omp = tmp / "omp-home"; (omp / "agent").mkdir(parents=True)
    (omp / "agent" / "mcp.json").write_text("{}", encoding="utf-8")
    dsh = tmp / "dsh-home"; (dsh / "profiles" / "desktop").mkdir(parents=True)
    (dsh / "profiles" / "desktop" / "cordis.patch.yml").write_text("# s\n", encoding="utf-8")
    vault = tmp / "vault"; vault.mkdir()
    return omp, dsh, vault


def install(vault, omp, dsh, tmp, apply=True, extra=()):
    args = ["-RepoRoot", str(REPO), "-VaultRoot", str(vault),
            "-OmpHome", str(omp), "-DshHome", str(dsh),
            "-SkillsRoot", str(tmp / "skills")]
    if apply:
        args.append("-Apply")
    return ps(INSTALL, args + list(extra))


def hold_canonical_lock(tmp, hold_seconds=6):
    marker = tmp / "held.marker"
    proc = subprocess.Popen(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(LOCKHOLD),
         "-Common", str(COMMON), "-LockDir", str(tmp / "vault" / ".oab"),
         "-Marker", str(marker), "-HoldSeconds", str(hold_seconds)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    deadline = time.time() + 15
    while not marker.exists() and time.time() < deadline:
        time.sleep(0.1)
    return proc, marker.exists()


def snapshot_state(vault):
    state = {}
    for p in vault.rglob("*"):
        if p.is_file():
            state[p.relative_to(vault).as_posix()] = p.stat().st_mtime_ns
    return state


@unittest.skipUnless(POWERSHELL, "Windows PowerShell not found on PATH")
class TestC1SharedLock(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="oab-p42-c1-"))
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))
        self.omp, self.dsh, self.vault = make_env(self.tmp)
        proc = install(self.vault, self.omp, self.dsh, self.tmp)
        self.assertEqual(proc.returncode, 0, proc.stderr[-1200:])

    def test_active_install_lock_blocks_uninstall(self):
        holder, held = hold_canonical_lock(self.tmp)
        try:
            self.assertTrue(held, "lock holder did not acquire canonical lock")
            before = snapshot_state(self.vault)
            proc = ps(UNINSTALL, ["-VaultRoot", str(self.vault), "-Apply"])
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("holds the lock", proc.stderr)
            self.assertEqual(before, snapshot_state(self.vault),
                             "blocked uninstall must not change any file")
        finally:
            holder.wait(timeout=30)
        after = ps(UNINSTALL, ["-VaultRoot", str(self.vault), "-Apply"])
        self.assertEqual(after.returncode, 0, (after.stderr or "")[-1200:])
        self.assertFalse((self.vault / "AGENTS.md").exists())

    def test_active_uninstall_lock_blocks_install(self):
        # The canonical lock file IS the uninstall lock (same name/dir);
        # holding it must block a competing install.
        holder, held = hold_canonical_lock(self.tmp)
        try:
            self.assertTrue(held)
            before = snapshot_state(self.vault)
            proc = install(self.vault, self.omp, self.dsh, self.tmp)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("holds the lock", proc.stderr)
            self.assertEqual(before, snapshot_state(self.vault),
                             "blocked install must not change any file")
        finally:
            holder.wait(timeout=30)
        after = install(self.vault, self.omp, self.dsh, self.tmp)
        self.assertEqual(after.returncode, 0, (after.stderr or "")[-1200:])
        self.assertTrue((self.vault / ".oab" / "ownership.json").exists())

    def test_custom_backup_root_cannot_bypass_canonical_lock(self):
        custom_root = self.tmp / "custom backups elsewhere"
        custom_root.mkdir()
        holder, held = hold_canonical_lock(self.tmp)
        try:
            self.assertTrue(held)
            proc = ps(BACKUP, ["-VaultRoot", str(self.vault),
                               "-BackupRoot", str(custom_root),
                               "-AgentHome", str(self.omp), "-Agent", "OMP",
                               "-SnapshotId", "c1snap", "-Apply",
                               "-ConfirmQuiescent", "-FixtureMode"])
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("holds the lock", proc.stderr)
            self.assertEqual(list(custom_root.iterdir()), [],
                             "blocked backup must not write to its custom root")
        finally:
            holder.wait(timeout=30)
        ok = ps(BACKUP, ["-VaultRoot", str(self.vault),
                         "-BackupRoot", str(custom_root),
                         "-AgentHome", str(self.omp), "-Agent", "OMP",
                         "-SnapshotId", "c1snap", "-Apply",
                         "-ConfirmQuiescent", "-FixtureMode"])
        self.assertEqual(ok.returncode, 0, (ok.stderr or "")[-1200:])
        self.assertTrue((custom_root / "c1snap" / "snapshot.json").exists())

    def test_blocked_then_released_interrupted_operation_recoverable(self):
        # Hold lock, fail one op, release, then both ops still work
        # (lock files never wedge; stale handling intact).
        holder, held = hold_canonical_lock(self.tmp, hold_seconds=3)
        self.assertTrue(held)
        blocked = install(self.vault, self.omp, self.dsh, self.tmp)
        self.assertNotEqual(blocked.returncode, 0)
        holder.wait(timeout=30)
        ok = install(self.vault, self.omp, self.dsh, self.tmp)
        self.assertEqual(ok.returncode, 0, (ok.stderr or "")[-1200:])
        ok2 = ps(UNINSTALL, ["-VaultRoot", str(self.vault), "-Apply"])
        self.assertEqual(ok2.returncode, 0, (ok2.stderr or "")[-1200:])


class TestC2ExplicitVault(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="oab-p42-c2-"))
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))

    def _save(self, sessions, vault, use_flag=True, env_extra=None, input_path=None):
        inp = input_path or write_input(self.tmp, "in.json", base_record(project="C2"))
        cmd = [sys.executable, str(BRIDGE), "save", "--root", str(sessions),
               "--reviewed", "--input", str(inp)]
        if use_flag:
            cmd += ["--vault-root", str(vault)]
        env = None
        if env_extra:
            env = dict(os.environ)
            env.update(env_extra)
        return subprocess.run(cmd, capture_output=True, text=True,
                              encoding="utf-8", timeout=60, env=env)

    def test_nested_root_without_flag_fails_closed(self):
        # Exact reviewer repro (NF-1): nested sessions root, no --vault-root.
        vault = self.tmp / "vault"
        sessions = vault / "deep" / "Sessions"
        sessions.mkdir(parents=True)
        (sessions / "checkpoints").mkdir(); (sessions / "transcripts").mkdir()
        inside = write_input(vault, "in.json", base_record(project="Nested"))
        proc = self._save(sessions, vault, use_flag=False, input_path=inside)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("ambiguous", (proc.stderr or "") + (proc.stdout or ""))
        self.assertEqual(list((sessions / "checkpoints").glob("*.json")), [],
                         "no checkpoint may be written when the vault is ambiguous")

    def test_nested_root_with_flag_rejects_vault_internal_input(self):
        vault = self.tmp / "vault2"
        sessions = vault / "deep" / "Sessions"
        sessions.mkdir(parents=True)
        (sessions / "checkpoints").mkdir(); (sessions / "transcripts").mkdir()
        inside = write_input(vault, "in.json", base_record(project="Nested2"))
        proc = self._save(sessions, vault, use_flag=True, input_path=inside)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("outside the vault", proc.stderr)
        self.assertEqual(list((sessions / "checkpoints").glob("*.json")), [])

    def test_sessions_root_env_without_vault_fails_closed(self):
        vault = self.tmp / "vault3"
        sessions = vault / "Sessions"
        sessions.mkdir(parents=True)
        (sessions / "checkpoints").mkdir(); (sessions / "transcripts").mkdir()
        proc = self._save(sessions, vault, use_flag=False,
                          env_extra={"OAB_SESSIONS_ROOT": str(sessions)})
        self.assertEqual(proc.returncode, 1)
        self.assertIn("ambiguous", (proc.stderr or "") + (proc.stdout or ""))

    def test_env_sessions_plus_vault_accepted(self):
        vault = self.tmp / "vault4"
        sessions = vault / "deep" / "Sessions"
        sessions.mkdir(parents=True)
        (sessions / "checkpoints").mkdir(); (sessions / "transcripts").mkdir()
        proc = self._save(sessions, vault, use_flag=False,
                          env_extra={"OAB_SESSIONS_ROOT": str(sessions),
                                     "OAB_VAULT_ROOT": str(vault)})
        self.assertEqual(proc.returncode, 0, (proc.stderr or "")[-800:])
        self.assertEqual(len(list((sessions / "checkpoints").glob("*.json"))), 1)

    def test_custom_root_without_flag_fails_closed_even_when_named_sessions(self):
        # A directory merely named Sessions proves nothing (C2 rule).
        vault = self.tmp / "real-vault"
        sessions = vault / "Sessions"
        sessions.mkdir(parents=True)
        (sessions / "checkpoints").mkdir(); (sessions / "transcripts").mkdir()
        proc = self._save(sessions, vault, use_flag=False)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("ambiguous", (proc.stderr or "") + (proc.stdout or ""))


if __name__ == "__main__":
    unittest.main(verbosity=2)
