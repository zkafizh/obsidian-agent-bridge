"""Session Bridge tests: the Phase 1 probes as reproducible automated tests.

All tests use isolated temporary directories with synthetic data only.
Run: python -m unittest tests.test_session_bridge -v   (or: python tests/test_session_bridge.py)
"""

import concurrent.futures
import json
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from conftest import BRIDGE, base_record, make_sessions_root, run_bridge, tempdir, write_input


class BridgeCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempdir()
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))
        self.sessions = make_sessions_root(self.tmp)
        self.outside = self.tmp / "outside"
        self.outside.mkdir(parents=True)

    def save(self, record=None, *, name="in.json", reviewed=True, raw=None):
        path = write_input(self.outside, name, record if record is not None else base_record(), raw=raw)
        args = ["save"]
        if reviewed:
            args.append("--reviewed")
        args += ["--input", str(path), "--root", str(self.sessions)]
        return run_bridge(args)

    def save_ok(self, record=None, **kw):
        rc, out, err = self.save(record, **kw)
        self.assertEqual(rc, 0, err)
        return json.loads(out)["checkpoint_id"]


class TestSaveListResume(BridgeCase):
    def test_save_requires_reviewed(self):
        rc, _, err = self.save(reviewed=False)
        self.assertEqual(rc, 1)
        self.assertIn("--reviewed", err)

    def test_save_list_resume_round_trip(self):
        cid = self.save_ok()
        rc, out, err = run_bridge(["list", "--root", str(self.sessions), "--project", "Test Project"])
        self.assertEqual(rc, 0, err)
        rows = json.loads(out)
        self.assertEqual([r["checkpoint_id"] for r in rows], [cid])

        rc, out, err = run_bridge(["resume", "--root", str(self.sessions), "--latest",
                                   "--project", "Test Project"])
        self.assertEqual(rc, 0, err)
        self.assertEqual(json.loads(out)["checkpoint_id"], cid)

        rc, out, err = run_bridge(["resume", "--root", str(self.sessions), cid])
        self.assertEqual(rc, 0, err)
        record = json.loads(out)
        self.assertEqual(record["summary"], "Synthetic test summary.")
        self.assertEqual(record["checkpoint_version"], 1)

    def test_resume_unknown_project_fails(self):
        self.save_ok()
        rc, _, _ = run_bridge(["resume", "--root", str(self.sessions), "--latest",
                               "--project", "Nope"])
        self.assertEqual(rc, 1)

    def test_env_vault_root_override(self):
        path = write_input(self.outside, "env.json", base_record())
        rc, out, err = run_bridge(
            ["save", "--reviewed", "--input", str(path)],
            env_extra={"OAB_VAULT_ROOT": str(self.sessions.parent)},
        )
        self.assertEqual(rc, 0, err)
        self.assertTrue(json.loads(out)["checkpoint_id"])

    def test_default_root_is_bridge_directory(self):
        # Copy the bridge into the Sessions dir; no --root/env must still work.
        sessions = make_sessions_root(self.tmp / "plain", with_bridge_copy=True)
        bridge_copy = sessions / "session_bridge.py"
        path = write_input(self.outside, "plain.json", base_record(project="Plain"))
        import subprocess
        proc = subprocess.run([sys.executable, str(bridge_copy), "save", "--reviewed",
                               "--input", str(path)], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(list((sessions / "checkpoints").glob("*.json")))


class TestRejections(BridgeCase):
    def test_secret_rejected_without_echoing_value(self):
        token = "sk-" + "A" * 20
        rc, _, err = self.save(base_record(summary=f"leaked {token} here"))
        self.assertEqual(rc, 1)
        self.assertNotIn(token, err)

    def test_path_traversal_rejected(self):
        rc, _, _ = self.save(base_record(modified_files=["../escape.md"]))
        self.assertEqual(rc, 1)

    def test_absolute_working_directory_rejected(self):
        rc, _, _ = self.save(base_record(working_directory="C:" + chr(92) + "Users" + chr(92) + "someone" + chr(92) + "elsewhere"))
        self.assertEqual(rc, 1)

    def test_malformed_json_rejected(self):
        rc, _, err = self.save(raw="{not json")
        self.assertEqual(rc, 1)
        self.assertIn("UTF-8 JSON", err)

    def test_duplicate_keys_rejected(self):
        rc, _, err = self.save(raw='{"source_agent":"omp","source_agent":"dsh"}')
        self.assertEqual(rc, 1)
        self.assertIn("duplicate", err)

    def test_unexpected_field_rejected(self):
        rc, _, _ = self.save(base_record(extra_field="x"))
        self.assertEqual(rc, 1)

    def test_stdin_input(self):
        rc, out, err = run_bridge(
            ["save", "--root", str(self.sessions), "--reviewed", "--input", "-"],
            stdin=json.dumps(base_record()),
        )
        self.assertEqual(rc, 0, err)
        self.assertIn("checkpoint_id", out)


class TestExport(BridgeCase):
    def test_export_reviewed_turns(self):
        cid = self.save_ok()
        turns = write_input(self.outside, "turns.json",
                            {"turns": [{"role": "user", "text": "Hello?"},
                                       {"role": "assistant", "text": "Hi."}]})
        rc, out, err = run_bridge(["export", "--root", str(self.sessions), cid,
                                   "--reviewed", "--input", str(turns)])
        self.assertEqual(rc, 0, err)
        self.assertEqual(json.loads(out)["turns"], 2)
        self.assertTrue((self.sessions / "transcripts" / f"{cid}.md").exists())

    def test_export_system_role_rejected(self):
        cid = self.save_ok()
        turns = write_input(self.outside, "bad.json",
                            {"turns": [{"role": "system", "text": "hidden"}]})
        rc, _, _ = run_bridge(["export", "--root", str(self.sessions), cid,
                               "--reviewed", "--input", str(turns)])
        self.assertEqual(rc, 1)

    def test_export_requires_reviewed(self):
        cid = self.save_ok()
        turns = write_input(self.outside, "turns.json",
                            {"turns": [{"role": "user", "text": "Hello?"}]})
        rc, _, _ = run_bridge(["export", "--root", str(self.sessions), cid,
                               "--input", str(turns)])
        self.assertEqual(rc, 1)


class TestConcurrency(BridgeCase):
    def test_concurrent_saves_no_overwrite(self):
        def one(i):
            path = write_input(self.outside, f"c{i}.json",
                               base_record(summary=f"Concurrent {i}"))
            return run_bridge(["save", "--root", str(self.sessions), "--reviewed",
                               "--input", str(path)])
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(one, range(8)))
        self.assertTrue(all(rc == 0 for rc, _, _ in results))
        ids = {json.loads(out)["checkpoint_id"] for _, out, _ in results}
        self.assertEqual(len(ids), 8)
        self.assertEqual(len(list((self.sessions / "checkpoints").glob("*.json"))), 8)


if __name__ == "__main__":
    unittest.main(verbosity=2)
