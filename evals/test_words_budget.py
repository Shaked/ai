import json
import os
from pathlib import Path
import re
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
BUDGET = json.loads((ROOT / "evals/words-budget.json").read_text())
PRINTABLE = re.compile(rb"[\x21-\x7e]")


def files():
    listed = subprocess.run(["git", "ls-files", "-z", "plugins"], cwd=ROOT, capture_output=True, check=True).stdout
    return [n for n in listed.decode().split("\0") if n]


def words(name):
    """The count `LC_ALL=C wc -w` gives (GNU): a word is a run of non-space bytes holding a printable ASCII byte.
    Counted here because the CI runner's wc (uutils) counts emoji-only runs as words and so disagrees."""
    return sum(1 for token in (ROOT / name).read_bytes().split() if PRINTABLE.search(token))


def md_words():
    return sum(words(n) for n in files() if n.endswith(".md") and n.split("/")[1] not in BUDGET["excluded"])


class WordsBudgetTest(unittest.TestCase):
    def test_md_words_stay_within_the_budget(self):
        self.assertLessEqual(md_words(), BUDGET["max_md"], "the .md words under plugins/ grew; the budget only shrinks")

    def test_count_matches_gnu_wc_when_it_is_there(self):
        version = subprocess.run(["wc", "--version"], capture_output=True, text=True).stdout
        if "GNU coreutils" not in version:
            self.skipTest("wc is not GNU")
        for name in files():
            counted = subprocess.run(["wc", "-w", name], cwd=ROOT, capture_output=True, text=True, check=True,
                                     env={**os.environ, "LC_ALL": "C"}).stdout
            self.assertEqual(words(name), int(counted.split()[0]), name)


if __name__ == "__main__":
    unittest.main()
