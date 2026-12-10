"""Exact test inventory guard (Phase 4.2 / C3).

Replaces the count-only guard: discovery must match
``tests/expected-tests.txt`` EXACTLY — every expected ID must be collected,
every collected ID must be listed (so adding/renaming/removing a test forces
a deliberate inventory edit), and IDs must be unique. Works from both the
staging tree and an exported release tree (the inventory ships under tests/).

The comparison logic lives in :func:`compare_inventory` so negative-control
tests can prove detection without touching the real inventory.
"""

import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
INVENTORY = Path(__file__).resolve().parent / "expected-tests.txt"


def load_inventory(path=INVENTORY):
    ids = [line.strip() for line in Path(path).read_text(encoding="utf-8").splitlines()
           if line.strip() and not line.lstrip().startswith("#")]
    return ids


def collect_ids():
    loader = unittest.TestLoader()
    suite = loader.discover(str(REPO / "tests"), pattern="test_*.py",
                            top_level_dir=str(REPO))
    ids = []

    def walk(node):
        for item in node:
            if isinstance(item, unittest.TestSuite):
                walk(item)
            else:
                ids.append(item.id())

    walk(suite)
    return ids


def compare_inventory(collected, expected):
    """Return (missing, unexpected, duplicates).

    - missing:    expected but not collected (deleted/renamed test)
    - unexpected: collected but not listed (unregistered new test)
    - duplicates: repeated IDs on either side
    """
    collected_list = list(collected)
    expected_list = list(expected)
    duplicates = sorted({i for i in collected_list if collected_list.count(i) > 1} |
                        {i for i in expected_list if expected_list.count(i) > 1})
    missing = sorted(set(expected_list) - set(collected_list))
    unexpected = sorted(set(collected_list) - set(expected_list))
    return missing, unexpected, duplicates


class TestCollectionGuard(unittest.TestCase):
    def test_inventory_exists_and_matches_discovery_exactly(self):
        self.assertTrue(INVENTORY.is_file(),
                        f"missing inventory: {INVENTORY.name} (regenerate deliberately)")
        expected = load_inventory()
        collected = collect_ids()
        missing, unexpected, duplicates = compare_inventory(collected, expected)
        problems = []
        if missing:
            problems.append(f"{len(missing)} expected test(s) not collected, e.g. {missing[:3]}")
        if unexpected:
            problems.append(f"{len(unexpected)} unregistered test(s) collected, e.g. {unexpected[:3]} "
                            "(update expected-tests.txt deliberately)")
        if duplicates:
            problems.append(f"duplicate test IDs: {duplicates[:3]}")
        self.assertFalse(problems, "; ".join(problems))

    def test_security_modules_are_in_inventory(self):
        expected = load_inventory()
        for module in ("test_session_bridge", "test_skills", "test_install",
                       "test_adversarial", "test_bridge_security",
                       "test_remediation"):
            self.assertTrue(any(f".{module}." in i for i in expected),
                            f"inventory must register module: {module}")


class TestInventoryGuardLogic(unittest.TestCase):
    """Negative controls: the guard must detect removal, addition, duplication."""

    BASE = ["tests.test_remediation.TestH1JournalContainment.test_a",
            "tests.test_remediation.TestH1JournalContainment.test_b",
            "tests.test_session_bridge.TestSaveListResume.test_c"]

    def test_detects_removed_expected_test(self):
        # A test deleted from the code stays in the inventory -> missing.
        missing, unexpected, duplicates = compare_inventory(self.BASE[:-1], self.BASE)
        self.assertEqual(missing, [self.BASE[-1]])
        self.assertEqual(unexpected, [])
        self.assertEqual(duplicates, [])

    def test_detects_unregistered_added_test(self):
        # A new test collected but not listed -> unexpected (forces a
        # deliberate inventory edit).
        missing, unexpected, duplicates = compare_inventory(
            self.BASE + ["tests.x.TestY.test_z"], self.BASE)
        self.assertEqual(unexpected, ["tests.x.TestY.test_z"])
        self.assertEqual(missing, [])
        self.assertEqual(duplicates, [])

    def test_detects_duplicate_ids(self):
        missing, unexpected, duplicates = compare_inventory(
            self.BASE + [self.BASE[0]], self.BASE)
        self.assertIn(self.BASE[0], duplicates)

    def test_clean_sets_pass(self):
        self.assertEqual(compare_inventory(self.BASE, self.BASE), ([], [], []))


if __name__ == "__main__":
    unittest.main(verbosity=2)
