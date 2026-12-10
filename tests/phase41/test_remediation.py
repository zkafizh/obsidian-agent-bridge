"""Phase 4.1 remediation tests: the six release blockers + weak-test fixes.

Every case runs in disposable temp fixtures. PowerShell is Windows-only;
absent PowerShell the class skips with a reason (honest skip).
Run: python -m unittest tests.phase41.test_remediation -v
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
from conftest import base_record, make_sessions_root, run_bridge, tempdir, write_input  # noqa: E402

INSTALL = REPO / "install" / "Install.ps1"
UNINSTALL = REPO / "install" / "Uninstall.ps1"
BACKUP = REPO / "recovery" / "Backup-Vault.ps1"
COMMON = REPO / "recovery" / "Recovery.Common.ps1"
CRASH = REPO / "tests" / "phase41" / "crash_child.ps1"
LOCKHOLD = REPO / "tests" / "phase41" / "lock_hold.ps1"
POWERSHELL = shutil.which("powershell")


def ps(script, args, timeout=180):
    return subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                           "-File", str(script), *args],
                          capture_output=True, text=True, encoding="utf-8", timeout=timeout)


def ps_expr(expr, timeout=120):
    return subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                           "-Command", expr], capture_output=True, text=True,
                          encoding="utf-8", timeout=timeout)


def make_env(tmp):
    omp = tmp / "omp-home"; (omp / "agent").mkdir(parents=True)
    (omp / "agent" / "mcp.json").write_text("{}", encoding="utf-8")
    dsh = tmp / "dsh-home"; (dsh / "profiles" / "desktop").mkdir(parents=True)
    (dsh / "profiles" / "desktop" / "cordis.patch.yml").write_text("# s\n", encoding="utf-8")
    vault = tmp / "vault"; vault.mkdir()
    return omp, dsh, vault


def install_args(omp, dsh, vault, tmp, apply=True, extra=()):
    args = ["-RepoRoot", str(REPO), "-VaultRoot", str(vault),
            "-OmpHome", str(omp), "-DshHome", str(dsh),
            "-SkillsRoot", str(tmp / "skills")]
    if apply:
        args.append("-Apply")
    return args + list(extra)


def sha256(path):
    import hashlib
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


@unittest.skipUnless(POWERSHELL, "Windows PowerShell not found on PATH")
class TestH1JournalContainment(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="oab-p41-h1-"))
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))

    def _plant(self, vault, work, target_abs, tmp_abs, name="journal-" + "a" * 32):
        journal = work / name
        journal.mkdir(parents=True, exist_ok=True)
        record = {
            "Version": 2, "TargetRel": target_abs, "TempRel": tmp_abs,
            "RollbackRel": "rollback-" + "b" * 32 + ".bak",
            "OldSHA256": "", "NewSHA256": "0" * 64,
        }
        (journal / "replace-journal.json").write_text(json.dumps(record), encoding="utf-8")
        return journal

    def test_absolute_journal_target_rejected_and_victim_unchanged(self):
        omp, dsh, vault = make_env(self.tmp)
        victim = self.tmp / "victim.txt"
        victim.write_text("VICTIM\n", encoding="utf-8")
        work = vault / ".oab-backup" / "journal-work"
        journal = self._plant(vault, work, str(victim), str(victim))
        proc = ps_expr(f". '{COMMON}'; Invoke-OabRecovery '{journal}' '{vault}' '{work}'")
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(victim.read_text(encoding="utf-8"), "VICTIM\n")

    def test_dotdot_journal_target_rejected(self):
        omp, dsh, vault = make_env(self.tmp)
        work = vault / ".oab-backup" / "journal-work"
        journal = self._plant(vault, work, "../outside.txt", "AGENTS.md.oab-tmp-" + "c" * 32)
        victim = vault.parent / "outside.txt"
        victim.write_text("OUTSIDE\n", encoding="utf-8")
        proc = ps_expr(f". '{COMMON}'; Invoke-OabRecovery '{journal}' '{vault}' '{work}'")
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(victim.read_text(encoding="utf-8"), "OUTSIDE\n")

    def test_preview_makes_no_writes_even_with_journal(self):
        omp, dsh, vault = make_env(self.tmp)
        work = vault / ".oab-backup" / "journal-work"
        journal = self._plant(vault, work, "AGENTS.md", "AGENTS.md.oab-tmp-" + "c" * 32)
        before = {p.relative_to(self.tmp): p.stat().st_mtime_ns
                  for p in self.tmp.rglob("*") if p.is_file()}
        proc = ps(INSTALL, install_args(omp, dsh, vault, self.tmp, apply=False))
        self.assertEqual(proc.returncode, 0, proc.stderr[-1200:])
        after = {p.relative_to(self.tmp): p.stat().st_mtime_ns
                 for p in self.tmp.rglob("*") if p.is_file()}
        self.assertEqual(before, after, "preview must not modify any file")
        self.assertFalse((vault / ".oab").exists(), "preview must not create state")

    def test_malformed_journal_schema_fails_closed(self):
        omp, dsh, vault = make_env(self.tmp)
        work = vault / ".oab-backup" / "journal-work"
        journal = work / ("journal-" + "d" * 32)
        journal.mkdir(parents=True)
        (journal / "replace-journal.json").write_text('{"Version": 2, "TargetRel": "AGENTS.md", "Extra": 1}', encoding="utf-8")
        proc = ps_expr(f". '{COMMON}'; Invoke-OabRecovery '{journal}' '{vault}' '{work}'")
        self.assertNotEqual(proc.returncode, 0)


@unittest.skipUnless(POWERSHELL, "Windows PowerShell not found on PATH")
class TestH2OwnershipContainment(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="oab-p41-h2-"))
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))
        self.omp, self.dsh, self.vault = make_env(self.tmp)
        proc = ps(INSTALL, install_args(self.omp, self.dsh, self.vault, self.tmp))
        self.assertEqual(proc.returncode, 0, proc.stderr[-1200:])

    def _rewrite_backups(self, payload):
        path = self.vault / ".oab" / "ownership.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["Backups"] = payload
        path.write_text(json.dumps(data), encoding="utf-8")

    def test_absolute_backup_paths_rejected_without_creating_victim(self):
        victim = self.tmp / "created-outside.txt"
        evil = self.tmp / "evil.txt"; evil.write_text("EVIL\n", encoding="utf-8")
        self._rewrite_backups([{"Path": str(victim), "BackupPath": str(evil)}])
        proc = ps(UNINSTALL, ["-VaultRoot", str(self.vault), "-Apply", "-RestoreBackups"])
        self.assertNotEqual(proc.returncode, 0)
        self.assertFalse(victim.exists(), "no file may be created outside the vault")

    def test_dotdot_backup_paths_rejected(self):
        outside = self.tmp / "outside2.txt"; outside.write_text("OUT\n", encoding="utf-8")
        self._rewrite_backups([{"Path": "../../outside2.txt", "BackupPath": "AGENTS.md"}])
        proc = ps(UNINSTALL, ["-VaultRoot", str(self.vault), "-Apply", "-RestoreBackups"])
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(outside.read_text(encoding="utf-8"), "OUT\n")

    def test_duplicate_ownership_entries_rejected(self):
        path = self.vault / ".oab" / "ownership.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["Files"].append(dict(data["Files"][0]))
        path.write_text(json.dumps(data), encoding="utf-8")
        proc = ps(UNINSTALL, ["-VaultRoot", str(self.vault), "-Apply"])
        self.assertNotEqual(proc.returncode, 0)
        self.assertTrue((self.vault / "AGENTS.md").exists(), "refusal must not delete anything")


@unittest.skipUnless(POWERSHELL, "Windows PowerShell not found on PATH")
class TestM1FailedReinstall(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="oab-p41-m1-"))
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))
        self.omp, self.dsh, self.vault = make_env(self.tmp)

    def test_failed_reinstall_preserves_previous_ownership_and_uninstall_works(self):
        first = ps(INSTALL, install_args(self.omp, self.dsh, self.vault, self.tmp))
        self.assertEqual(first.returncode, 0, first.stderr[-1200:])
        ownership = self.vault / ".oab" / "ownership.json"
        before = ownership.read_bytes()

        failed = ps(INSTALL, install_args(self.omp, self.dsh, self.vault, self.tmp,
                                          extra=("-FixtureMode", "-FixtureFailAfterStep", "boom")))
        self.assertNotEqual(failed.returncode, 0)
        self.assertTrue(ownership.exists(), "previous ownership manifest must survive")
        self.assertEqual(ownership.read_bytes(), before)

        preview = ps(UNINSTALL, ["-VaultRoot", str(self.vault)])
        self.assertEqual(preview.returncode, 0, (preview.stderr or "")[-1200:])
        applied = ps(UNINSTALL, ["-VaultRoot", str(self.vault), "-Apply"])
        self.assertEqual(applied.returncode, 0, (applied.stderr or "")[-1200:])
        self.assertFalse((self.vault / "AGENTS.md").exists())

    def test_reinstall_preserves_user_file_backup(self):
        first = ps(INSTALL, install_args(self.omp, self.dsh, self.vault, self.tmp))
        self.assertEqual(first.returncode, 0, first.stderr[-1200:])
        (self.vault / "AGENTS.md").write_text("USER EDIT\n", encoding="utf-8")
        failed = ps(INSTALL, install_args(self.omp, self.dsh, self.vault, self.tmp,
                                          extra=("-FixtureMode", "-FixtureFailAfterStep", "boom")))
        self.assertNotEqual(failed.returncode, 0)
        # Rollback restores the user's edit, not the template.
        self.assertEqual((self.vault / "AGENTS.md").read_text(encoding="utf-8"), "USER EDIT\n")


@unittest.skipUnless(POWERSHELL, "Windows PowerShell not found on PATH")
class TestM5TransactionalUninstall(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="oab-p41-m5-"))
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))
        self.omp, self.dsh, self.vault = make_env(self.tmp)
        proc = ps(INSTALL, install_args(self.omp, self.dsh, self.vault, self.tmp))
        self.assertEqual(proc.returncode, 0, proc.stderr[-1200:])

    def test_interrupted_uninstall_is_recovered_on_next_apply(self):
        state = self.vault / ".oab"
        journal = state / ("uninstall-" + "e" * 32)
        journal.mkdir()
        # Simulate a crash after staging+deleting: file absent, journal present.
        victim = self.vault / "AGENTS.md"
        backup = journal / "001.bak"
        shutil.copy2(victim, backup)
        (journal / "uninstall-journal.json").write_text(json.dumps({
            "Version": 1,
            "Files": [{"Path": "AGENTS.md", "BackupName": "001.bak", "SHA256": sha256(backup)}],
        }), encoding="utf-8")
        victim.unlink()
        self.assertFalse(victim.exists())
        proc = ps(UNINSTALL, ["-VaultRoot", str(self.vault), "-Apply"])
        self.assertEqual(proc.returncode, 0, (proc.stderr or "")[-1500:])
        # Recovery restored the staged file, then uninstall removed it cleanly.
        self.assertFalse(victim.exists())
        self.assertFalse(journal.exists())

    def test_tampered_uninstall_journal_fails_closed(self):
        state = self.vault / ".oab"
        journal = state / ("uninstall-" + "f" * 32)
        journal.mkdir()
        (journal / "001.bak").write_text("TAMPERED\n", encoding="utf-8")
        (journal / "uninstall-journal.json").write_text(json.dumps({
            "Version": 1,
            "Files": [{"Path": "AGENTS.md", "BackupName": "001.bak", "SHA256": "0" * 64}],
        }), encoding="utf-8")
        proc = ps(UNINSTALL, ["-VaultRoot", str(self.vault), "-Apply"])
        self.assertNotEqual(proc.returncode, 0)
        self.assertTrue((self.vault / "AGENTS.md").exists())

    def test_preview_has_zero_writes(self):
        before = {p.relative_to(self.vault): p.stat().st_mtime_ns
                  for p in self.vault.rglob("*") if p.is_file()}
        proc = ps(UNINSTALL, ["-VaultRoot", str(self.vault)])
        self.assertEqual(proc.returncode, 0, (proc.stderr or "")[-1200:])
        after = {p.relative_to(self.vault): p.stat().st_mtime_ns
                 for p in self.vault.rglob("*") if p.is_file()}
        self.assertEqual(before, after)


class TestM4BridgeNestedContainment(unittest.TestCase):
    def setUp(self):
        self.tmp = tempdir()
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))

    def test_nested_sessions_root_rejects_input_in_vault(self):
        vault = self.tmp / "vault"
        sessions = vault / "deep" / "Sessions"
        sessions.mkdir(parents=True)
        (sessions / "checkpoints").mkdir()
        (sessions / "transcripts").mkdir()
        inside = write_input(vault, "inside.json", base_record(project="Nested"))
        rc, _, err = run_bridge(["save", "--root", str(sessions), "--vault-root", str(vault),
                                 "--reviewed", "--input", str(inside)])
        self.assertEqual(rc, 1, err)
        self.assertIn("outside the vault", err)

    def test_sessions_root_must_be_inside_vault(self):
        vault = self.tmp / "vault2"; vault.mkdir()
        other = self.tmp / "elsewhere" / "Sessions"; other.mkdir(parents=True)
        (other / "checkpoints").mkdir(); (other / "transcripts").mkdir()
        out = write_input(self.tmp, "ok.json", base_record(project="Ok"))
        rc, _, err = run_bridge(["save", "--root", str(other), "--vault-root", str(vault),
                                 "--reviewed", "--input", str(out)])
        self.assertEqual(rc, 1)
        self.assertIn("inside <vault-root>", err)

    def test_input_outside_vault_still_accepted(self):
        sessions = make_sessions_root(self.tmp, with_bridge_copy=False)
        outside = write_input(self.tmp / "outside", "ok.json", base_record(project="Ok"))
        rc, out, err = run_bridge(["save", "--root", str(sessions), "--vault-root", str(sessions.parent),
                                   "--reviewed", "--input", str(outside)])
        self.assertEqual(rc, 0, err)
        self.assertIn("checkpoint_id", out)


class TestL2L3ScannerAndExport(unittest.TestCase):
    def test_scanner_flags_absolute_user_paths_generically(self):
        # No personal name is embedded anywhere: the scanner must flag a
        # synthetic absolute user path via its generic pattern.
        tmp = Path(tempfile.mkdtemp(prefix="oab-p41-scan-"))
        self.addCleanup(lambda: shutil.rmtree(tmp, ignore_errors=True))
        sample = tmp / "sample.txt"
        sample.write_text("path: C:" + chr(92) + "Users" + chr(92) + "alice"
                          + chr(92) + "notes.txt\n", encoding="utf-8")
        import re
        import importlib.util
        spec = importlib.util.spec_from_file_location("scan_gate", REPO / "tools" / "scan_gate.py")
        gate = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(gate)
        self.assertRegex(sample.read_text(encoding="utf-8"), gate.PATTERNS["abs_home_path"])

    def test_release_export_excludes_internal_papers(self):
        tmp = Path(tempfile.mkdtemp(prefix="oab-p41-export-"))
        self.addCleanup(lambda: shutil.rmtree(tmp, ignore_errors=True))
        out = tmp / "release"
        proc = subprocess.run([sys.executable, str(REPO / "tools" / "release_export.py"),
                               "--out", str(out)], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr[-1500:])
        names = {p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()}
        self.assertFalse(any(n.startswith("docs/") for n in names), "docs must never be exported")
        self.assertIn("release-allowlist.txt", names)
        self.assertIn("LICENSE", names)
        self.assertIn("SECURITY.md", names)


class TestEnvironmentIsolation(unittest.TestCase):
    def test_short_form_temp_path_install(self):
        if not POWERSHELL:
            self.skipTest("Windows PowerShell not found on PATH")
        tmp = Path(tempfile.mkdtemp(prefix="oab-p41-shortpath-"))
        self.addCleanup(lambda: shutil.rmtree(tmp, ignore_errors=True))
        long_vault = tmp / "a long directory name with spaces" / "vault"
        long_vault.mkdir(parents=True)
        probe = subprocess.run(["cmd", "/c", "for %I in (\"" + str(long_vault) + "\") do @echo %~sI"],
                               capture_output=True, text=True, encoding="utf-8")
        short = Path(probe.stdout.strip())
        if not short.exists():
            self.skipTest("short 8.3 path unavailable on this volume")
        omp, dsh, _ = make_env(tmp)
        proc = ps(INSTALL, ["-RepoRoot", str(REPO), "-VaultRoot", str(short),
                            "-OmpHome", str(omp), "-DshHome", str(dsh),
                            "-SkillsRoot", str(tmp / "skills"), "-Apply"])
        self.assertEqual(proc.returncode, 0, (proc.stderr or "")[-1500:])
        self.assertTrue((long_vault / "AGENTS.md").exists())

    def test_module_path_isolation(self):
        if not POWERSHELL:
            self.skipTest("Windows PowerShell not found on PATH")
        tmp = Path(tempfile.mkdtemp(prefix="oab-p41-modpath-"))
        self.addCleanup(lambda: shutil.rmtree(tmp, ignore_errors=True))
        empty_modules = tmp / "empty-modules"; empty_modules.mkdir()
        omp, dsh, vault = make_env(tmp)
        env = dict(os.environ, PSModulePath=str(empty_modules))
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(INSTALL),
             "-RepoRoot", str(REPO), "-VaultRoot", str(vault),
             "-OmpHome", str(omp), "-DshHome", str(dsh),
             "-SkillsRoot", str(tmp / "skills"), "-Apply"],
            capture_output=True, text=True, encoding="utf-8", timeout=180, env=env)
        self.assertEqual(proc.returncode, 0, (proc.stderr or "")[-1500:])
        self.assertTrue((vault / "AGENTS.md").exists())


class TestHardening(unittest.TestCase):
    def setUp(self):
        self.tmp = tempdir()
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))

    def test_new_common_token_shapes_rejected(self):
        sessions = make_sessions_root(self.tmp, with_bridge_copy=False)
        outside = self.tmp / "outside"
        for token in ("glpat-" + "A" * 20, "npm_" + "b" * 36):
            path = write_input(outside, "t.json", base_record(summary=f"token {token}"))
            rc, _, err = run_bridge(["save", "--root", str(sessions), "--reviewed",
                                     "--input", str(path)])
            self.assertEqual(rc, 1, token)
            self.assertNotIn(token, err)

    def test_skill_root_inside_vault_refused(self):
        vault = self.tmp / "vault"; (vault / "skills").mkdir(parents=True)
        write_input(vault / "skills" / "demo", "SKILL.md",
                    raw="---\nname: demo\ndescription: Demo skill.\n---\n\nBody\n")
        proc = subprocess.run([sys.executable, str(REPO / "skills" / "tools" / "build_index.py"),
                               "--skills-root", str(vault / "skills"),
                               "--index-out", str(self.tmp / "i.md"),
                               "--manifest-out", str(self.tmp / "m.json"),
                               "--vault-root", str(vault)],
                              capture_output=True, text=True, encoding="utf-8")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("inside the vault", proc.stderr)

    def test_malformed_manifest_controlled_error(self):
        vault = self.tmp / "vault"
        (vault / "Memory").mkdir(parents=True)
        for rel in ("AGENTS.md", "Memory/Index.md", "Memory/Preferences.md",
                    "Workflows/Agent-Handover.md", "Sessions/README.md"):
            (vault / rel).parent.mkdir(parents=True, exist_ok=True)
            (vault / rel).write_text("# x\n", encoding="utf-8")
        bad = self.tmp / "bad.json"; bad.write_text("{not json", encoding="utf-8")
        proc = subprocess.run([sys.executable, str(REPO / "skills" / "tools" / "verify_workspace.py"),
                               "--vault-root", str(vault), "--mcp-manifest", str(bad)],
                              capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("not readable JSON", proc.stdout)
        self.assertNotIn("Traceback", proc.stderr)

    def test_fixture_failure_switch_requires_fixture_mode(self):
        if not POWERSHELL:
            self.skipTest("Windows PowerShell not found on PATH")
        tmp = Path(tempfile.mkdtemp(prefix="oab-p41-switch-"))
        self.addCleanup(lambda: shutil.rmtree(tmp, ignore_errors=True))
        omp, dsh, vault = make_env(tmp)
        proc = ps(INSTALL, ["-RepoRoot", str(REPO), "-VaultRoot", str(vault),
                            "-OmpHome", str(omp), "-DshHome", str(dsh),
                            "-SkillsRoot", str(tmp / "skills"), "-Apply",
                            "-FixtureFailAfterStep", "boom"])
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("only available with -FixtureMode", proc.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
