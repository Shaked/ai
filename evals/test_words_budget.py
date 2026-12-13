import json
from pathlib import Path
import re
import subprocess
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
BUDGET = json.loads((ROOT / "evals/words-budget.json").read_text())
PRINTABLE = re.compile(rb"[\x21-\x7e]")


def files():
    listed = subprocess.run(["git", "ls-files", "-z", "plugins"], cwd=ROOT, capture_output=True, check=True).stdout
    return [n for n in listed.decode().split("\0") if n]


def count(data):
    """`LC_ALL=C wc -w` (GNU): a run of non-space bytes holding a printable ASCII byte. Counted here
    because the CI runner's wc (uutils) counts emoji-only runs as words and so disagrees."""
    return sum(1 for token in data.split() if PRINTABLE.search(token))


def words(name):
    return count((ROOT / name).read_bytes())


def md_words():
    return sum(words(n) for n in files() if n.endswith(".md") and n.split("/")[1] not in BUDGET["excluded"])


def base_max_md():
    """max_md as committed on origin/main, or None when this checkout has no origin/main copy of the budget or that copy has no max_md key."""
    try:
        shown = subprocess.run(["git", "show", "origin/main:evals/words-budget.json"], cwd=ROOT, capture_output=True, check=True, text=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    return json.loads(shown).get("max_md")


class WordsBudgetTest(unittest.TestCase):
    def test_md_words_stay_within_the_budget(self):
        self.assertLessEqual(md_words(), BUDGET["max_md"], "the .md words under plugins/ grew; the budget only shrinks")

    def test_max_md_did_not_grow_past_origin_main(self):
        base = base_max_md()
        if base is None:
            self.skipTest("origin/main has no max_md to compare: no origin/main copy of evals/words-budget.json here, or no max_md key in it")
        self.assertLessEqual(BUDGET["max_md"], base, "max_md grew past origin/main; the budget only shrinks")

    def test_no_origin_main_gives_no_base(self):
        with mock.patch.object(subprocess, "run", side_effect=subprocess.CalledProcessError(128, "git")):
            self.assertIsNone(base_max_md())
        with mock.patch.object(subprocess, "run", side_effect=FileNotFoundError("git")):
            self.assertIsNone(base_max_md())

    def test_origin_main_without_max_md_skips_with_a_reason(self):
        shown = subprocess.CompletedProcess(["git"], 0, stdout="{}")
        with mock.patch.object(subprocess, "run", return_value=shown):
            self.assertIsNone(base_max_md())
            with self.assertRaises(unittest.SkipTest):
                WordsBudgetTest("test_max_md_did_not_grow_past_origin_main").test_max_md_did_not_grow_past_origin_main()

    def test_count_rule(self):
        self.assertEqual(count(b"a b\n"), 2)
        self.assertEqual(count(b"a \xc2\xb7 b"), 2)
        self.assertEqual(count(b"\xe2\x9c\x85 ok"), 1)


if __name__ == "__main__":
    unittest.main()
