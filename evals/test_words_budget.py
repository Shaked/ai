import json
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


def count(data):
    """What GNU `LC_ALL=C wc -w` counts: a token of non-space bytes with a printable ASCII byte in it.
    Done in Python because the CI runner's wc also counts a token of only non-ASCII symbols (a lone emoji)."""
    return sum(1 for token in data.split() if PRINTABLE.search(token))


def words(name):
    return count((ROOT / name).read_bytes())


def md_words():
    return sum(words(n) for n in files() if n.endswith(".md") and n.split("/")[1] not in BUDGET["excluded"])


class WordsBudgetTest(unittest.TestCase):
    def test_md_words_stay_within_the_budget(self):
        self.assertLessEqual(md_words(), BUDGET["max_md"], "the .md words under plugins/ grew; the budget only shrinks")

    def test_count_rule_on_three_cases(self):
        self.assertEqual(count(b"a b\n"), 2)
        self.assertEqual(count(b"a \xc2\xb7 b"), 2)
        self.assertEqual(count(b"\xe2\x9c\x85 ok"), 1)


if __name__ == "__main__":
    unittest.main()
