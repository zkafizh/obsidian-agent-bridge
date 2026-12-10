"""Phase 4 adversarial filesystem + crash-recovery tests (synthetic only).

PowerShell cases skip with a reason when PowerShell is absent. Crash windows
are produced deterministically by tests/phase41/crash_child.ps1, which
replaces exactly one boundary helper in a child process; there is no
production switch.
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
INSTALL = REPO / "install" / "Install.ps1"
UNINSTALL = REPO / "install" / "Uninstall.ps1"
BACKUP = REPO / "recovery" / "Backup-Vault.ps1"
RESTORE = REPO / "recovery" / "Restore-Vault.ps1"
CRASH = REPO / "tests" / "phase41" / "crash_child.ps1"
LOCKHOLD = REPO / "tests" / "phase41" / "lock_hold.ps1"
COMMON = REPO / "recovery" / "Recovery.Common.ps1"
POWERSHELL = shutil.which("powershell")


def ps(script, args, timeout=180):
    return subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                           "-File", str(script), *args],
                          capture_output=True, text=True, encoding="utf-8", timeout=timeout)


def ps_expr(expr, timeout=120):
    return subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                           "-Command", expr], capture_output=True, text=True,
                          encoding="utf-8", timeout=timeout)


def make_homes(tmp):
    omp = tmp / "omp-home"
    (omp / "agent").mkdir(parents=True)
    (omp / "agent" / "mcp.json").write_text("{}", encoding="utf-8")
    dsh = tmp / "dsh-home"
    (dsh / "profiles" / "desktop").mkdir(parents=True)
    (dsh / "profiles" / "desktop" / "cordis.patch.yml").write_text("# synthetic\n", encoding="utf-8")
    return omp, dsh


def install(vault, omp, dsh, apply=True, extra=()):
    args = ["-RepoRoot", str(REPO), "-VaultRoot", str(vault),
            "-OmpHome", str(omp), "-DshHome", str(dsh),
            "-SkillsRoot", str(vault.parent / "skills")]
    if apply:
        args.append("-Apply")
    return ps(INSTALL, args + list(extra))


class AdversarialCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="oab-p4-"))
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))
        self.omp, self.dsh = make_homes(self.tmp)
        self.vault = self.tmp / "vault"
        self.vault.mkdir()


class TestUnicodeAndSpaces(AdversarialCase):
    def test_unicode_vault_path_installs(self):
        vault = self.tmp / "vault üñïçødé 日本語"
        vault.mkdir()
        proc = install(vault, self.omp, self.dsh)
        self.assertEqual(proc.returncode, 0, (proc.stderr or "")[-1500:])
        self.assertTrue((vault / "AGENTS.md").exists())
        self.assertTrue((vault / ".oab" / "ownership.json").exists())


@unittest.skipUnless(POWERSHELL, "Windows PowerShell not found")
class TestLinks(AdversarialCase):
    def _junction(self, link, target):
        return subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)],
                              capture_output=True, text=True, encoding="utf-8")

    def test_junction_vault_root_refused(self):
        outside = self.tmp / "outside"; outside.mkdir()
        link = self.tmp / "jvault"
        if self._junction(link, outside).returncode != 0:
            self.skipTest("junction creation unavailable on this host")
        proc = install(link, self.omp, self.dsh)
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(list(outside.iterdir()), [])

    def test_symlinked_parent_refused(self):
        real = self.tmp / "real-parent"; (real / "vault").mkdir(parents=True)
        link_parent = self.tmp / "link-parent"
        if self._junction(link_parent, real).returncode != 0:
            self.skipTest("junction creation unavailable on this host")
        proc = install(link_parent / "vault", self.omp, self.dsh)
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(list((real / "vault").iterdir()), [])

    def test_symlink_file_in_vault_refused(self):
        outside_file = self.tmp / "outside-target.py"
        outside_file.write_text("ORIGINAL OUTSIDE\n", encoding="utf-8")
        sessions = self.vault / "Sessions"; sessions.mkdir()
        link = sessions / "session_bridge.py"
        try:
            os.symlink(outside_file, link)
        except (OSError, NotImplementedError):
            self.skipTest("file symlink creation needs a privilege this host does not grant")
        proc = install(self.vault, self.omp, self.dsh)
        self.assertNotEqual(proc.returncode, 0, "installer must refuse a symlinked destination")
        self.assertEqual(outside_file.read_text(encoding="utf-8"), "ORIGINAL OUTSIDE\n")


@unittest.skipUnless(POWERSHELL, "Windows PowerShell not found")
class TestTraversal(AdversarialCase):
    def test_dotdot_vault_root_rejected(self):
        (self.tmp / "a").mkdir()
        sneaky = self.tmp / "a" / ".." / "vault"
        proc = install(sneaky, self.omp, self.dsh, apply=False)
        self.assertNotEqual(proc.returncode, 0)
        self.assertFalse((self.tmp / "vault" / "AGENTS.md").exists())


@unittest.skipUnless(POWERSHELL, "Windows PowerShell not found")
class TestConcurrency(AdversarialCase):
    def test_lock_is_mutually_exclusive(self):
        marker = self.tmp / "held.marker"
        holder = subprocess.Popen(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(LOCKHOLD),
             "-Common", str(COMMON), "-LockDir", str(self.vault / ".oab"),
             "-Marker", str(marker), "-HoldSeconds", "5"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            deadline = time.time() + 10
            while not marker.exists() and time.time() < deadline:
                time.sleep(0.1)
            self.assertTrue(marker.exists(), "holder did not acquire the lock")
            blocked = install(self.vault, self.omp, self.dsh)
            self.assertNotEqual(blocked.returncode, 0)
            self.assertIn("holds the lock", blocked.stderr)
            self.assertFalse((self.vault / ".oab" / "ownership.json").exists(),
                             "a blocked install must not write state")
        finally:
            holder.wait(timeout=30)
        after = install(self.vault, self.omp, self.dsh)
        self.assertEqual(after.returncode, 0, (after.stderr or "")[-1500:])
        self.assertTrue((self.vault / ".oab" / "ownership.json").exists())


@unittest.skipUnless(POWERSHELL, "Windows PowerShell not found")
class TestTampering(AdversarialCase):
    def test_tampered_ownership_hash_preserves_file(self):
        proc = install(self.vault, self.omp, self.dsh)
        self.assertEqual(proc.returncode, 0, (proc.stderr or "")[-1500:])
        path = self.vault / ".oab" / "ownership.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["Files"][0]["SHA256"] = "0" * 64
        path.write_text(json.dumps(data), encoding="utf-8")
        proc = ps(UNINSTALL, ["-VaultRoot", str(self.vault), "-Apply"])
        self.assertEqual(proc.returncode, 0, (proc.stderr or "")[-1500:])
        self.assertTrue((self.vault / data["Files"][0]["Path"]).exists())

    def test_tampered_snapshot_payload_detected(self):
        backup_root = self.tmp / "backups"; backup_root.mkdir()
        (self.vault / "Memory").mkdir(parents=True, exist_ok=True)
        (self.vault / "Memory" / "Index.md").write_text("# fixture\n", encoding="utf-8")
        proc = ps(BACKUP, ["-VaultRoot", str(self.vault), "-BackupRoot", str(backup_root),
                           "-AgentHome", str(self.omp), "-Agent", "OMP", "-SnapshotId", "snap-1",
                           "-Apply", "-ConfirmQuiescent", "-FixtureMode"])
        self.assertEqual(proc.returncode, 0, (proc.stderr or "")[-1500:])
        payload = backup_root / "snap-1" / "vault" / "Memory" / "Index.md"
        payload.write_text("TAMPERED\n", encoding="utf-8")
        stage = self.tmp / "stages"; stage.mkdir()
        proc = ps(RESTORE, ["-BackupRoot", str(backup_root), "-SnapshotId", "snap-1",
                            "-StageRoot", str(stage), "-RestoreId", "r1", "-Apply"])
        self.assertNotEqual(proc.returncode, 0)
        self.assertFalse((stage / "r1").exists())


@unittest.skipUnless(POWERSHELL, "Windows PowerShell not found")
class TestCrashRecovery(AdversarialCase):
    def _run_crash(self, stage):
        work = self.vault / ".oab-backup" / "journal-work"
        target = self.vault / "AGENTS.md"
        old = self.tmp / "old.md"; old.write_text("OLD\n", encoding="utf-8")
        new = self.tmp / "new.md"; new.write_text("NEW\n", encoding="utf-8")
        target.write_text("OLD\n", encoding="utf-8")
        proc = ps(CRASH, ["-Stage", stage, "-Common", str(COMMON), "-From", str(new),
                          "-To", str(target), "-TargetRoot", str(self.vault), "-WorkDir", str(work)])
        self.assertEqual(proc.returncode, 42, proc.stderr[-1200:])
        journals = list(work.glob("journal-*")) if work.exists() else []
        self.assertEqual(len(journals), 1, "crash must leave exactly one journal")
        return target, work, journals[0]

    def test_crash_after_rename_recovers_new_content(self):
        target, work, journal = self._run_crash("after-rename")
        self.assertEqual(target.read_text(encoding="utf-8"), "NEW\n")
        note = ps_expr(f". '{COMMON}'; Invoke-OabRecovery '{journal}' '{self.vault}' '{work}'")
        self.assertEqual(note.returncode, 0, note.stderr[-1200:])
        self.assertIn("completed-new-content", note.stdout)
        self.assertFalse((journal / "replace-journal.json").exists())

    def test_crash_before_move_recovers_from_temp(self):
        target, work, journal = self._run_crash("before-move")
        self.assertEqual(target.read_text(encoding="utf-8"), "OLD\n")
        note = ps_expr(f". '{COMMON}'; Invoke-OabRecovery '{journal}' '{self.vault}' '{work}'")
        self.assertEqual(note.returncode, 0, note.stderr[-1200:])
        self.assertIn("completed-from-temp", note.stdout)
        self.assertEqual(target.read_text(encoding="utf-8"), "NEW\n")

    def test_preview_does_not_recover(self):
        target, work, journal = self._run_crash("before-move")
        proc = install(self.vault, self.omp, self.dsh, apply=False)
        self.assertEqual(proc.returncode, 0, (proc.stderr or "")[-1200:])
        self.assertTrue((journal / "replace-journal.json").exists(), "preview must not mutate")
        self.assertEqual(target.read_text(encoding="utf-8"), "OLD\n")

    def test_apply_recovery_then_install_succeeds(self):
        _, work, journal = self._run_crash("after-rename")
        proc = install(self.vault, self.omp, self.dsh)
        self.assertEqual(proc.returncode, 0, (proc.stderr or "")[-1500:])
        self.assertFalse(journal.exists())
        self.assertTrue((self.vault / ".oab" / "ownership.json").exists())


@unittest.skipUnless(POWERSHELL, "Windows PowerShell not found")
class TestPermissionsAndLeftovers(AdversarialCase):
    def test_destination_directory_collision_fails_closed(self):
        (self.vault / "AGENTS.md").mkdir()  # a directory where a file belongs
        proc = install(self.vault, self.omp, self.dsh)
        self.assertNotEqual(proc.returncode, 0)
        self.assertFalse((self.vault / "Sessions" / "session_bridge.py").exists(),
                         "failed install must roll back created files")

    def test_unexpected_files_in_managed_dirs_preserved(self):
        proc = install(self.vault, self.omp, self.dsh)
        self.assertEqual(proc.returncode, 0, (proc.stderr or "")[-1500:])
        extra = self.vault / "Sessions" / "my-notes.txt"
        extra.write_text("mine\n", encoding="utf-8")
        proc = ps(UNINSTALL, ["-VaultRoot", str(self.vault), "-Apply"])
        self.assertEqual(proc.returncode, 0, (proc.stderr or "")[-1500:])
        self.assertTrue(extra.exists())


class TestPowerShell7(unittest.TestCase):
    def test_pwsh7_install_fixture(self):
        pwsh = shutil.which("pwsh")
        if not pwsh:
            self.skipTest("PowerShell 7 (pwsh) not installed on this host")
        tmp = Path(tempfile.mkdtemp(prefix="oab-p4-pwsh7-"))
        self.addCleanup(lambda: shutil.rmtree(tmp, ignore_errors=True))
        vault = tmp / "vault"; vault.mkdir()
        omp, dsh = make_homes(tmp)
        proc = subprocess.run(
            [pwsh, "-NoProfile", "-File", str(INSTALL),
             "-RepoRoot", str(REPO), "-VaultRoot", str(vault),
             "-OmpHome", str(omp), "-DshHome", str(dsh),
             "-SkillsRoot", str(tmp / "skills"), "-Apply"],
            capture_output=True, text=True, encoding="utf-8", timeout=180)
        self.assertEqual(proc.returncode, 0, (proc.stderr or "")[-1500:])
        self.assertTrue((vault / "AGENTS.md").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
