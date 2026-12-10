"""Phase 6 portability regression tests: Windows 8.3 short-path aliases.

Covers the CI portability fix in Get-OabAttributes while proving the
security invariants it used to backstop remain enforced: absolute-drive
requirement, traversal rejection, junction/reparse rejection, canonical
containment, and one shared operation lock across short/long aliases.

Real short-path fixtures are used where the host provides them (8.3 name
generation must already be enabled; nothing here changes host security
settings). Skips state the exact missing capability.

Run: python -m unittest tests.phase43.test_path_portability -v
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

COMMON = REPO / "recovery" / "Recovery.Common.ps1"
INSTALL = REPO / "install" / "Install.ps1"
UNINSTALL = REPO / "install" / "Uninstall.ps1"
CRASH = REPO / "tests" / "phase41" / "crash_child.ps1"
LOCKHOLD = REPO / "tests" / "phase41" / "lock_hold.ps1"
POWERSHELL = shutil.which("powershell")


def ps(script, args, timeout=180):
    return subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                           "-File", str(script), *args],
                          capture_output=True, text=True, encoding="utf-8", timeout=timeout)


def ps_expr(expr, timeout=120):
    return subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                           "-Command", expr],
                          capture_output=True, text=True, encoding="utf-8", timeout=timeout)


def short_of(path):
    """Return the 8.3 short form of an existing path, or None if unavailable.

    Runs through PowerShell: Python's list2cmdline quote escaping corrupts
    `cmd /c for %I in ("...")` parsing. Unchanged output means the host has
    no short alias for this path (8.3 generation disabled) -> None.
    """
    expr = f"(cmd /c 'for %I in (\"{path}\") do @echo %~sI') | Out-String"
    proc = ps_expr(expr)
    out = (proc.stdout or "").strip()
    if proc.returncode != 0 or not out or '"' in out:
        return None
    if out.lower() == str(path).lower():
        return None
    if not out.lower().startswith(("c:\\", "d:\\")):
        return None
    return out


def make_space_root(tmp):
    root = tmp / "space dir here"
    root.mkdir(parents=True, exist_ok=True)
    return root


@unittest.skipUnless(POWERSHELL, "Windows PowerShell not found on PATH")
class TestShortPathAcceptance(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="oab-p6-sp-"))
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))
        self.space = make_space_root(self.tmp)

    def test_get_oab_attributes_accepts_short_alias(self):
        target = self.space / "sample file.txt"
        target.write_text("synthetic\n", encoding="utf-8")
        short = short_of(target)
        if short is None:
            self.skipTest("8.3 short names unavailable on this volume/host")
        expr = (f". '{COMMON}'; $a = Get-OabAttributes '{short}'; "
                f"if ($null -eq $a) {{ 'NULL' }} else {{ 'OK' }}")
        proc = ps_expr(expr)
        self.assertEqual(proc.returncode, 0, proc.stderr[-800:])
        self.assertIn("OK", proc.stdout)
        self.assertNotIn("normalized local drive path", proc.stderr)

    def test_traversal_relative_and_unc_still_rejected(self):
        # Traversal: walked component-by-component; '..' hits Join-OabPath.
        proc = ps_expr(f". '{COMMON}'; Get-OabAttributes 'C:\\Windows\\..\\Windows\\notepad.exe'")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("Unsafe path component", proc.stderr)
        # Relative and UNC/device spellings fail the absolute-drive regex.
        for bad in ("foo\\bar", "\\\\server\\share\\x", "\\\\?\\C:\\x", "C:/windows/notepad.exe"):
            proc = ps_expr(f". '{COMMON}'; Get-OabAttributes '{bad}'")
            self.assertNotEqual(proc.returncode, 0, bad)
            self.assertIn("Expected a normalized local drive path", proc.stderr, bad)

    def test_junction_reparse_still_rejected(self):
        outside = self.tmp / "outside"
        outside.mkdir()
        (outside / "file.txt").write_text("x\n", encoding="utf-8")
        junc = self.space / "junc"
        r = subprocess.run(["cmd", "/c", "mklink", "/J", str(junc), str(outside)],
                           capture_output=True, text=True, encoding="utf-8")
        if r.returncode != 0:
            self.skipTest("junction creation unavailable on this host")
        proc = ps_expr(f". '{COMMON}'; Get-OabAttributes '{junc}\\file.txt'")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("Reparse point in path", proc.stderr)


@unittest.skipUnless(POWERSHELL, "Windows PowerShell not found on PATH")
class TestAliasSharedLock(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="oab-p6-lock-"))
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))
        self.vault = make_space_root(self.tmp) / "vault alias"
        self.vault.mkdir(parents=True, exist_ok=True)
        self.short_vault = short_of(self.vault)
        self.long_lock_dir = self.vault / ".oab"
        self.long_lock_dir.mkdir(exist_ok=True)

    def _hold(self, lock_dir, seconds=5):
        marker = self.tmp / f"held-{len(list(self.tmp.glob('held-*')))}.marker"
        proc = subprocess.Popen(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(LOCKHOLD),
             "-Common", str(COMMON), "-LockDir", str(lock_dir), "-Marker", str(marker),
             "-HoldSeconds", str(seconds)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        deadline = time.time() + 15
        while not marker.exists() and time.time() < deadline:
            time.sleep(0.1)
        return proc, marker.exists()

    def _try_acquire(self, vault_arg):
        return ps_expr(
            f". '{COMMON}'; try {{ Acquire-OabVaultLock '{vault_arg}' | Out-Null; 'ACQUIRED' }} "
            f"catch {{ 'REFUSED:' + $_.Exception.Message }}")

    def test_short_and_long_aliases_share_one_lock(self):
        if self.short_vault is None:
            self.skipTest("8.3 short names unavailable on this volume/host")
        # Hold via the LONG alias, try to acquire via the SHORT alias.
        holder, held = self._hold(self.long_lock_dir)
        try:
            self.assertTrue(held, "holder did not acquire the long-form lock")
            proc = self._try_acquire(self.short_vault)
            self.assertIn("REFUSED", proc.stdout)
            self.assertIn("holds the lock", proc.stdout)
        finally:
            holder.wait(timeout=30)
        # Released -> short alias acquires the very same lock file.
        proc = self._try_acquire(self.short_vault)
        self.assertIn("ACQUIRED", proc.stdout, proc.stdout + proc.stderr)
        # That acquisition process has exited (handle released); remove the
        # leftover unheld lock file so the next cycle can CreateNew.
        leftover = self.long_lock_dir / "oab.lock"
        if leftover.exists():
            leftover.unlink()
        # Reverse direction: hold again, acquire via the LONG vault argument.
        holder, held = self._hold(self.long_lock_dir)
        try:
            self.assertTrue(held)
            proc = self._try_acquire(str(self.vault))
            self.assertIn("REFUSED", proc.stdout)
            self.assertIn("holds the lock", proc.stdout)
        finally:
            holder.wait(timeout=30)
        proc = self._try_acquire(str(self.vault))
        self.assertIn("ACQUIRED", proc.stdout, proc.stdout + proc.stderr)


@unittest.skipUnless(POWERSHELL, "Windows PowerShell not found on PATH")
class TestShortFormWorkflows(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="oab-p6-wf-"))
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))
        self.space = make_space_root(self.tmp)

    def test_crash_recovery_with_short_form_paths(self):
        short_space = short_of(self.space)
        if short_space is None:
            self.skipTest("8.3 short names unavailable on this volume/host")
        vault = self.space / "vault"
        vault.mkdir()
        (vault / "AGENTS.md").write_text("OLD\n", encoding="utf-8")
        new = self.space / "new.md"
        new.write_text("NEW\n", encoding="utf-8")
        work = vault / ".oab-backup" / "journal-work"
        # Short forms of every argument, exactly as a legacy host would see them.
        s_vault = short_of(vault)
        s_new = short_of(new)
        s_target = short_of(vault / "AGENTS.md")
        s_work = short_of(work)  # does not exist yet -> derive from short vault
        if s_work is None:
            s_work = s_vault + "\\.oab-backup\\journal-work"
        proc = ps(CRASH, ["-Stage", "after-rename", "-Common", str(COMMON),
                          "-From", s_new, "-To", s_target,
                          "-TargetRoot", s_vault, "-WorkDir", s_work])
        self.assertEqual(proc.returncode, 42, proc.stderr[-1000:])
        # Recovery must also work when the journal tree is addressed by the
        # short alias: locate the journal directory under the short work root.
        find = ps_expr(f"Get-ChildItem -LiteralPath '{s_work}' -Directory -Filter 'journal-*' | Select-Object -First 1 -ExpandProperty FullName")
        self.assertEqual(find.returncode, 0, find.stderr[-500:])
        journal = (find.stdout or "").strip()
        self.assertTrue(journal, "journal directory not found under short work root")
        note = ps_expr(f". '{COMMON}'; Invoke-OabRecovery '{journal}' '{s_vault}' '{s_work}'")
        self.assertEqual(note.returncode, 0, note.stderr[-800:])
        self.assertIn("completed-new-content", note.stdout)
        self.assertEqual((vault / "AGENTS.md").read_text(encoding="utf-8"), "NEW\n")

    def test_install_then_uninstall_via_short_vault_alias(self):
        short_vault = short_of(self.space)
        if short_vault is None:
            self.skipTest("8.3 short names unavailable on this volume/host")
        short_vault = short_vault + "\\vault alias install"
        omp = self.space / "omp"; (omp / "agent").mkdir(parents=True, exist_ok=True)
        (omp / "agent" / "mcp.json").write_text("{}", encoding="utf-8")
        dsh = self.space / "dsh"; (dsh / "profiles" / "desktop").mkdir(parents=True, exist_ok=True)
        (dsh / "profiles" / "desktop" / "cordis.patch.yml").write_text("# s\n", encoding="utf-8")
        proc = ps(INSTALL, ["-RepoRoot", str(REPO), "-VaultRoot", short_vault,
                            "-OmpHome", str(omp), "-DshHome", str(dsh),
                            "-SkillsRoot", str(self.space / "skills"), "-Apply"])
        self.assertEqual(proc.returncode, 0, (proc.stderr or "")[-1200:])
        # Uninstall through the LONG alias of the same directory.
        long_vault = self.space / "vault alias install"
        self.assertTrue((long_vault / "AGENTS.md").exists())
        proc = ps(UNINSTALL, ["-VaultRoot", str(long_vault), "-Apply"])
        self.assertEqual(proc.returncode, 0, (proc.stderr or "")[-1200:])
        self.assertFalse((long_vault / "AGENTS.md").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
