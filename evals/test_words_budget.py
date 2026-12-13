import json
import os
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
BUDGET = json.loads((ROOT / "evals/words-budget.json").read_text())


def md_words(per_file=None):
    listed = subprocess.run(["git", "ls-files", "-z", "plugins"], cwd=ROOT, capture_output=True, check=True).stdout
    total = 0
    for name in listed.decode().split("\0"):
        parts = name.split("/")
        if not name.endswith(".md") or parts[1] in BUDGET["excluded"]:
            continue
        counted = subprocess.run(["wc", "-w", name], cwd=ROOT, capture_output=True, text=True, check=True,
                                 env={**os.environ, "LC_ALL": "C"}).stdout
        total += int(counted.split()[0])
        if per_file is not None:
            per_file[name] = int(counted.split()[0])
    return total


class WordsBudgetTest(unittest.TestCase):
    def test_md_words_stay_within_the_budget(self):
        per_file = {}
        total = md_words(per_file)
        dirty = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True).stdout
        self.assertLessEqual(total, BUDGET["max_md"],
                             "the .md words under plugins/ grew; the budget only shrinks\n" + dirty + json.dumps(per_file, indent=0))


if __name__ == "__main__":
    unittest.main()
