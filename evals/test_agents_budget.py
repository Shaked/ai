import json
from pathlib import Path
import re
import subprocess
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
BUDGET_PATH = "evals/agents-md-budget.json"
BUDGET = json.loads((ROOT / BUDGET_PATH).read_text())
PRINTABLE = re.compile(rb"[\x21-\x7e]")


def count(data):
    """Same rule as test_words_budget.count: a run of non-space bytes holding a printable ASCII byte."""
    return sum(1 for token in data.split() if PRINTABLE.search(token))


def words(name):
    return count((ROOT / name).read_bytes())


def base_budget():
    """The budget as committed on origin/main, or None when this checkout has no origin/main copy of it."""
    try:
        shown = subprocess.run(["git", "show", f"origin/main:{BUDGET_PATH}"], cwd=ROOT, capture_output=True, check=True, text=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    return json.loads(shown)


class AgentsBudgetTest(unittest.TestCase):
    def test_budget_covers_agents_and_claude_md(self):
        self.assertEqual(sorted(BUDGET), ["AGENTS.md", "CLAUDE.md"])

    def test_files_stay_within_their_budgets(self):
        for name, limit in BUDGET.items():
            with self.subTest(file=name):
                self.assertLessEqual(words(name), limit, f"{name} grew past its word budget; the budget only shrinks")

    def test_budgets_did_not_grow_past_origin_main(self):
        base = base_budget()
        if base is None:
            self.skipTest("no origin/main copy of the agents budget")
        for name, limit in BUDGET.items():
            if name in base:
                with self.subTest(file=name):
                    self.assertLessEqual(limit, base[name], f"{name} budget grew past origin/main; the budget only shrinks")

    def test_claude_md_points_at_agents_md(self):
        self.assertEqual((ROOT / "CLAUDE.md").read_text(), "Read AGENTS.md for this repository's shared rules.\n")

    def test_no_origin_main_gives_no_base(self):
        with mock.patch.object(subprocess, "run", side_effect=subprocess.CalledProcessError(128, "git")):
            self.assertIsNone(base_budget())
        with mock.patch.object(subprocess, "run", side_effect=FileNotFoundError("git")):
            self.assertIsNone(base_budget())

    def test_count_rule(self):
        self.assertEqual(count(b"a b\n"), 2)
        self.assertEqual(count(b"a \xc2\xb7 b"), 2)
        self.assertEqual(count(b"\xe2\x9c\x85 ok"), 1)


if __name__ == "__main__":
    unittest.main()
