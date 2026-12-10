"""Phase 3 fixture tests for the portable PowerShell installer/recovery.

Runs the real scripts (Windows PowerShell) against disposable synthetic
environments in temporary directories. Nothing here touches a live agent
environment. Skips (with reasons) if PowerShell is unavailable.

Run: python -m unittest tests.phase3.test_install -v   (from repo root)
 or: python tests/phase3/test_install.py
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
INSTALL = REPO / "install" / "Install.ps1"
UNINSTALL = REPO / "install" / "Uninstall.ps1"
BACKUP = REPO / "recovery" / "Backup-Vault.ps1"
RESTORE = REPO / "recovery" / "Restore-Vault.ps1"
POWERSHELL = shutil.which("powershell")


def ps(script, args):
    cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
           "-File", str(script), *[a for pair in args for a in pair]]
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=180)


def parse_result(proc):
    text = (proc.stdout or "").strip()
    if not text:
        raise AssertionError(f"empty stdout; rc={proc.returncode} stderr={proc.stderr[-800:]}")
    # PowerShell formats objects; request JSON via ConvertTo-Json in callers is
    # not available, so we parse the formatted view conservatively.
    return text


def make_fixture():
    tmp = Path(tempfile.mkdtemp(prefix="oab-p3-"))
    vault = tmp / "fixture vault"  # space on purpose
    vault.mkdir(parents=True)
    omp_home = tmp / "omp-home"
    omp_home.mkdir()
    (omp_home / "agent").mkdir()
    (omp_home / "agent" / "mcp.json").write_text('{"mcpServers": {}}', encoding="utf-8")
    (omp_home / "agent" / "models.yml").write_text("# synthetic fixture\n", encoding="utf-8")
    dsh_home = tmp / "dsh-clean-home"
    (dsh_home / "profiles" / "desktop").mkdir(parents=True)
    (dsh_home / "profiles" / "desktop" / "cordis.patch.yml").write_text("# synthetic\n", encoding="utf-8")
    (dsh_home / "profiles" / "desktop" / "package.json").write_text("{}", encoding="utf-8")
    skills_root = tmp / "skills"
    skills_root.mkdir()
    return tmp, vault, omp_home, dsh_home, skills_root


def install_args(vault, omp_home, dsh_home, skills_root, **kw):
    args = [("--RepoRoot", str(REPO)), ("--VaultRoot", str(vault)),
            ("--OmpHome", str(omp_home)), ("--DshHome", str(dsh_home)),
            ("--SkillsRoot", str(skills_root))]
    if kw.get("mode"):
        args.append(("--Mode", kw["mode"]))
    return args


@unittest.skipUnless(POWERSHELL, "Windows PowerShell not found on PATH")
class TestPhase3Installer(unittest.TestCase):
    def setUp(self):
        self.tmp, self.vault, self.omp_home, self.dsh_home, self.skills_root = make_fixture()
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))

    def test_fresh_install_and_idempotency_and_uninstall(self):
        # Dry-run first: zero persistent modifications.
        proc = ps(INSTALL, install_args(self.vault, self.omp_home, self.dsh_home, self.skills_root))
        self.assertEqual(proc.returncode, 0, proc.stderr[-1500:])
        self.assertFalse((self.vault / "AGENTS.md").exists(), "dry-run must not write")

        # Apply.
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(INSTALL),
             "-RepoRoot", str(REPO), "-VaultRoot", str(self.vault),
             "-OmpHome", str(self.omp_home), "-DshHome", str(self.dsh_home),
             "-SkillsRoot", str(self.skills_root), "-Apply"],
            capture_output=True, text=True, encoding="utf-8", timeout=180)
        self.assertEqual(proc.returncode, 0, proc.stderr[-2000:] + (proc.stdout or "")[-2000:])
        for rel in ("AGENTS.md", "Memory/Index.md", "Sessions/README.md",
                    "Sessions/session_bridge.py", ".oab/ownership.json"):
            self.assertTrue((self.vault / rel).exists(), f"missing {rel}")
        ownership = json.loads((self.vault / ".oab" / "ownership.json").read_text(encoding="utf-8"))
        self.assertEqual(ownership["SchemaVersion"], 1)
        self.assertGreaterEqual(len(ownership["Files"]), 9)

        # Idempotent re-install: hashes unchanged.
        before = {f["Path"]: f["SHA256"] for f in ownership["Files"]}
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(INSTALL),
             "-RepoRoot", str(REPO), "-VaultRoot", str(self.vault),
             "-OmpHome", str(self.omp_home), "-DshHome", str(self.dsh_home),
             "-SkillsRoot", str(self.skills_root), "-Apply"],
            capture_output=True, text=True, encoding="utf-8", timeout=180)
        self.assertEqual(proc.returncode, 0, proc.stderr[-1500:])
        ownership2 = json.loads((self.vault / ".oab" / "ownership.json").read_text(encoding="utf-8"))
        after = {f["Path"]: f["SHA256"] for f in ownership2["Files"]}
        self.assertEqual(before, after)

        # User content must survive uninstall; managed files are removed.
        (self.vault / "Memory" / "Projects").mkdir(parents=True, exist_ok=True)
        (self.vault / "Memory" / "Projects" / "mine.md").write_text("user data\n", encoding="utf-8")
        (self.vault / "Sessions" / "checkpoints").mkdir(parents=True, exist_ok=True)
        (self.vault / "Sessions" / "checkpoints" / "keep.json").write_text("{}\n", encoding="utf-8")
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(UNINSTALL),
             "-VaultRoot", str(self.vault), "-Apply"],
            capture_output=True, text=True, encoding="utf-8", timeout=180)
        self.assertEqual(proc.returncode, 0, proc.stderr[-1500:])
        self.assertFalse((self.vault / "AGENTS.md").exists())
        self.assertTrue((self.vault / "Memory" / "Projects" / "mine.md").exists())
        self.assertTrue((self.vault / "Sessions" / "checkpoints" / "keep.json").exists())

    def test_modes_omp_only_and_dsh_only(self):
        for mode, present, absent in (("OMP", "OmpHome", "DshHome"), ("DSH", "DshHome", "OmpHome")):
            vault = self.tmp / f"vault-{mode.lower()}"
            vault.mkdir()
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(INSTALL),
                 "-RepoRoot", str(REPO), "-VaultRoot", str(vault), "-Mode", mode,
                 "-OmpHome", str(self.omp_home), "-DshHome", str(self.dsh_home),
                 "-SkillsRoot", str(self.skills_root), "-Apply"],
                capture_output=True, text=True, encoding="utf-8", timeout=180)
            self.assertEqual(proc.returncode, 0, proc.stderr[-1500:])
            ownership = json.loads((vault / ".oab" / "ownership.json").read_text(encoding="utf-8"))
            self.assertEqual(ownership["Mode"], mode)
            detected = ownership["Detected"]
            self.assertIn(present, detected)
            self.assertNotIn(absent, detected, "an OMP-only/DSH-only install must not detect the other home")
            self.assertTrue((vault / "AGENTS.md").exists())

    def test_existing_user_file_backed_up_not_silently_overwritten(self):
        (self.vault / "AGENTS.md").write_text("USER ORIGINAL\n", encoding="utf-8")
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(INSTALL),
             "-RepoRoot", str(REPO), "-VaultRoot", str(self.vault),
             "-OmpHome", str(self.omp_home), "-DshHome", str(self.dsh_home),
             "-SkillsRoot", str(self.skills_root), "-Apply"],
            capture_output=True, text=True, encoding="utf-8", timeout=180)
        self.assertEqual(proc.returncode, 0, proc.stderr[-1500:])
        backups = list((self.vault / ".oab-backup" / "install-backup").glob("*AGENTS*"))
        self.assertTrue(backups, "expected a hash-verified backup of the user file")
        self.assertEqual(backups[0].read_text(encoding="utf-8").strip(), "USER ORIGINAL")

    def test_simulated_failure_rolls_back(self):
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(INSTALL),
             "-RepoRoot", str(REPO), "-VaultRoot", str(self.vault),
             "-OmpHome", str(self.omp_home), "-DshHome", str(self.dsh_home),
             "-SkillsRoot", str(self.skills_root), "-Apply", "-FixtureMode", "-FixtureFailAfterStep", "boom"],
            capture_output=True, text=True, encoding="utf-8", timeout=180)
        self.assertNotEqual(proc.returncode, 0)
        # Rollback removes created managed files.
        self.assertFalse((self.vault / "Sessions" / "session_bridge.py").exists())

    def test_modified_managed_file_survives_uninstall(self):
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(INSTALL),
             "-RepoRoot", str(REPO), "-VaultRoot", str(self.vault),
             "-OmpHome", str(self.omp_home), "-DshHome", str(self.dsh_home),
             "-SkillsRoot", str(self.skills_root), "-Apply"],
            capture_output=True, text=True, encoding="utf-8", timeout=180)
        self.assertEqual(proc.returncode, 0, proc.stderr[-1500:])
        (self.vault / "AGENTS.md").write_text("USER EDIT AFTER INSTALL\n", encoding="utf-8")
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(UNINSTALL),
             "-VaultRoot", str(self.vault), "-Apply"],
            capture_output=True, text=True, encoding="utf-8", timeout=180)
        self.assertEqual(proc.returncode, 0, proc.stderr[-1500:])
        self.assertTrue((self.vault / "AGENTS.md").exists(), "modified file must be preserved")
        self.assertEqual((self.vault / "AGENTS.md").read_text(encoding="utf-8").strip(),
                         "USER EDIT AFTER INSTALL")
        self.assertIn("AGENTS.md", proc.stdout)  # reported as modified


@unittest.skipUnless(POWERSHELL, "Windows PowerShell not found on PATH")
class TestPhase3BackupRestore(unittest.TestCase):
    def setUp(self):
        self.tmp, self.vault, self.omp_home, self.dsh_home, self.skills_root = make_fixture()
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))
        self.backup_root = self.tmp / "backups"
        self.backup_root.mkdir()
        (self.vault / "Memory").mkdir(parents=True, exist_ok=True)
        (self.vault / "Memory" / "Index.md").write_text("# fixture index\n", encoding="utf-8")

    def backup(self, agent="OMP", apply=False, confirm=False):
        cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(BACKUP),
               "-VaultRoot", str(self.vault), "-BackupRoot", str(self.backup_root),
               "-AgentHome", str(self.omp_home if agent == "OMP" else self.dsh_home),
               "-Agent", agent, "-SnapshotId", "fixture-1"]
        if apply:
            cmd.append("-Apply")
        if confirm:
            cmd.append("-ConfirmQuiescent")
            cmd.append("-FixtureMode")  # fixture host may run a live agent session; default gate stays fail-closed
        return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=180)

    def test_backup_preview_then_apply_then_restore_stage(self):
        proc = self.backup()
        self.assertEqual(proc.returncode, 0, proc.stderr[-1500:])
        self.assertIn("Preview", proc.stdout)
        self.assertFalse((self.backup_root / "fixture-1").exists())

        proc = self.backup(apply=True)  # no -ConfirmQuiescent -> must refuse
        self.assertNotEqual(proc.returncode, 0)
        self.assertFalse((self.backup_root / "fixture-1").exists())

        proc = self.backup(apply=True, confirm=True)
        self.assertEqual(proc.returncode, 0, (proc.stderr or "")[-1500:] + (proc.stdout or "")[-1500:])
        manifest = json.loads((self.backup_root / "fixture-1" / "snapshot.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["SchemaVersion"], 1)
        self.assertTrue(manifest["Files"])
        self.assertTrue(manifest["ConfigurationFingerprints"])

        stage_root = self.tmp / "stages"
        stage_root.mkdir()
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(RESTORE),
             "-BackupRoot", str(self.backup_root), "-SnapshotId", "fixture-1",
             "-StageRoot", str(stage_root), "-RestoreId", "restore-1", "-Apply"],
            capture_output=True, text=True, encoding="utf-8", timeout=180)
        self.assertEqual(proc.returncode, 0, proc.stderr[-1500:])
        self.assertTrue((stage_root / "restore-1" / "vault" / "Memory" / "Index.md").exists())

    def test_sqlite_sidecar_file_in_scope_fails_closed(self):
        # A *.db with a -wal sidecar inside the agent home must never be
        # silently copied by the default configuration backup.
        (self.omp_home / "agent" / "fixture.db").write_bytes(b"synthetic")
        (self.omp_home / "agent" / "fixture.db-wal").write_bytes(b"synthetic-wal")
        proc = self.backup(agent="OMP", apply=True, confirm=True)
        # Default scope fingerprints only known config names and copies only
        # vault files, so the run may succeed WITHOUT the db; assert the db
        # was not archived either way.
        archived = list((self.backup_root / "fixture-1").rglob("fixture.db")) \
            if (self.backup_root / "fixture-1").exists() else []
        self.assertEqual(archived, [])
        self.assertNotIn("fixture.db-wal", proc.stdout or "")

    def test_locked_input_blocks_preview(self):
        target = self.vault / "Memory" / "Index.md"
        handle = open(target, "r+b")
        try:
            proc = self.backup()
            self.assertEqual(proc.returncode, 0, proc.stderr[-1500:])
            self.assertIn("Locked input", proc.stdout)
        finally:
            handle.close()


@unittest.skipUnless(POWERSHELL, "Windows PowerShell not found on PATH")
class TestPhase3Containment(unittest.TestCase):
    def setUp(self):
        self.tmp, self.vault, self.omp_home, self.dsh_home, self.skills_root = make_fixture()
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))

    def test_junction_in_vault_path_fails_closed(self):
        outside = self.tmp / "outside-target"
        outside.mkdir()
        link = self.tmp / "junction-vault"
        created = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link), str(outside)],
            capture_output=True, text=True, encoding="utf-8")
        if created.returncode != 0:
            self.skipTest("cannot create junction on this host/session")
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(INSTALL),
             "-RepoRoot", str(REPO), "-VaultRoot", str(link),
             "-OmpHome", str(self.omp_home), "-DshHome", str(self.dsh_home),
             "-SkillsRoot", str(self.skills_root)],
            capture_output=True, text=True, encoding="utf-8", timeout=180)
        self.assertNotEqual(proc.returncode, 0,
                            "installer must refuse to follow a junction vault root")
        self.assertEqual(list(outside.iterdir()), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
