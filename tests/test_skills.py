"""Skill index generation + workspace validation tests (synthetic only)."""

import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from conftest import BUILD_INDEX, DEMO_SKILLS, VERIFY, tempdir

SKILL_BODY = """---
name: {name}
description: {description}
license: MIT
---

# {name}

Synthetic test skill body.
"""


def make_skill(root: Path, name: str, description="Synthetic test skill."):
    directory = root / name
    (directory / "references").mkdir(parents=True)
    (directory / "SKILL.md").write_text(
        SKILL_BODY.format(name=name, description=description), encoding="utf-8")
    (directory / "references" / "note.md").write_text("synthetic\n", encoding="utf-8")
    return directory


class TestBuildIndex(unittest.TestCase):
    def setUp(self):
        self.tmp = tempdir()
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))
        self.skills_root = self.tmp / "skills root"  # space in path on purpose
        self.skills_root.mkdir(parents=True)

    def build(self, root=None):
        index_out = self.tmp / "index" / "shared-skills-index" / "SKILL.md"
        manifest_out = self.tmp / "manifest.json"
        proc = subprocess.run(
            [sys.executable, str(BUILD_INDEX), "--skills-root", str(root or self.skills_root),
             "--index-out", str(index_out), "--manifest-out", str(manifest_out)],
            capture_output=True, text=True, encoding="utf-8")
        return proc, index_out, manifest_out

    def test_generates_index_and_manifest(self):
        make_skill(self.skills_root, "alpha-skill", "Alpha synthetic skill.")
        make_skill(self.skills_root, "beta-skill", "Beta synthetic skill.")
        proc, index_out, manifest_out = self.build()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        index = index_out.read_text(encoding="utf-8")
        self.assertIn("- alpha-skill:", index)
        self.assertIn("- beta-skill:", index)
        manifest = json.loads(manifest_out.read_text(encoding="utf-8"))
        self.assertEqual(manifest["schemaVersion"], 1)
        self.assertEqual({s["directory"] for s in manifest["skills"]},
                         {"alpha-skill", "beta-skill"})
        for skill in manifest["skills"]:
            self.assertEqual(len(skill["entrySha256"]), 64)
            self.assertIn("references", skill["resources"])

    def test_name_mismatch_fails_closed(self):
        directory = make_skill(self.skills_root, "gamma-skill")
        (directory / "SKILL.md").write_text(
            SKILL_BODY.format(name="wrong-name", description="Mismatch."), encoding="utf-8")
        proc, _, _ = self.build()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("does not match", proc.stderr)

    def test_missing_description_fails_closed(self):
        directory = make_skill(self.skills_root, "delta-skill")
        (directory / "SKILL.md").write_text(
            "---\nname: delta-skill\n---\n\nBody.\n", encoding="utf-8")
        proc, _, _ = self.build()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("description is required", proc.stderr)

    def test_demo_skills_generate_cleanly(self):
        proc, index_out, manifest_out = self.build(root=DEMO_SKILLS)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        manifest = json.loads(manifest_out.read_text(encoding="utf-8"))
        self.assertEqual(len(manifest["skills"]), 3)


class TestVerifyWorkspace(unittest.TestCase):
    def setUp(self):
        self.tmp = tempdir()
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))
        self.vault = self.tmp / "vault"
        for rel in ("Memory", "Workflows", "Sessions"):
            (self.vault / rel).mkdir(parents=True)
        (self.vault / "AGENTS.md").write_text("# synthetic\n", encoding="utf-8")
        (self.vault / "Memory" / "Index.md").write_text("# synthetic\n", encoding="utf-8")
        (self.vault / "Memory" / "Preferences.md").write_text("# synthetic\n", encoding="utf-8")
        (self.vault / "Workflows" / "Agent-Handover.md").write_text("# synthetic\n", encoding="utf-8")
        (self.vault / "Sessions" / "README.md").write_text("# synthetic\n", encoding="utf-8")
        self.skills_root = self.tmp / "skills"
        self.skills_root.mkdir()
        make_skill(self.skills_root, "alpha-skill")

    def verify(self, extra=()):
        return subprocess.run(
            [sys.executable, str(VERIFY), "--vault-root", str(self.vault), *extra],
            capture_output=True, text=True, encoding="utf-8")

    def test_minimal_vault_passes(self):
        proc = self.verify()
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertTrue(json.loads(proc.stdout)["ok"])

    def test_missing_note_fails(self):
        (self.vault / "Memory" / "Index.md").unlink()
        proc = self.verify()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("Memory/Index.md", proc.stdout)

    def test_manifest_digest_drift_fails(self):
        index_out = self.tmp / "idx" / "SKILL.md"
        manifest_out = self.tmp / "manifest.json"
        proc = subprocess.run(
            [sys.executable, str(BUILD_INDEX), "--skills-root", str(self.skills_root),
             "--index-out", str(index_out), "--manifest-out", str(manifest_out)],
            capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        ok = self.verify(("--skills-root", str(self.skills_root),
                          "--skills-manifest", str(manifest_out)))
        self.assertEqual(ok.returncode, 0, ok.stdout)
        (self.skills_root / "alpha-skill" / "SKILL.md").write_text(
            "---\nname: alpha-skill\ndescription: Changed.\n---\n\nBody changed.\n",
            encoding="utf-8")
        drift = self.verify(("--skills-root", str(self.skills_root),
                             "--skills-manifest", str(manifest_out)))
        self.assertEqual(drift.returncode, 1)
        self.assertIn("digest changed", drift.stdout)

    def test_mcp_credential_field_rejected(self):
        mcp = self.tmp / "mcp.json"
        mcp.write_text(json.dumps({
            "schemaVersion": 1,
            "servers": [{"name": "x", "api_key": "synthetic-value"}],
        }), encoding="utf-8")
        proc = self.verify(("--mcp-manifest", str(mcp)))
        self.assertEqual(proc.returncode, 1)
        self.assertIn("credential-shaped", proc.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
