import json
import os
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
BUDGET = json.loads((ROOT / "evals/words-budget.json").read_text())


def md_words():
    listed = subprocess.run(["git", "ls-files", "-z", "plugins"], cwd=ROOT, capture_output=True, check=True).stdout
    total = 0
    for name in listed.decode().split("\0"):
        parts = name.split("/")
        if not name.endswith(".md") or parts[1] in BUDGET["excluded"]:
            continue
        counted = subprocess.run(["wc", "-w", name], cwd=ROOT, capture_output=True, text=True, check=True,
                                 env={**os.environ, "LC_ALL": "C"}).stdout
        total += int(counted.split()[0])
    return total


class WordsBudgetTest(unittest.TestCase):
    def test_md_words_stay_within_the_budget(self):
        self.assertLessEqual(md_words(), BUDGET["max_md"], "the .md words under plugins/ grew; the budget only shrinks")


if __name__ == "__main__":
    unittest.main()
