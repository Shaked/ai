"""Offline checks for the dispatcher-board pr-counts script. Each case builds a throwaway repository with an origin/main ref."""

import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "plugins/dispatcher-board/skills/dispatcher-board/scripts/pr-counts.py"
IDENTITY = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
            "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}
BUDGET = '{"excluded": ["task-janitor"], "max_md": 100}\n'


def git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, env={**os.environ, **IDENTITY})


class PrCounts(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)
        git(self.dir, "init", "-q")
        git(self.dir, "symbolic-ref", "HEAD", "refs/heads/main")
        self.write("evals/words-budget.json", BUDGET)
        self.write("plugins/demo/skills/demo/SKILL.md", "one two three\n")
        self.write("plugins/demo/notes.md", "alpha beta\n")
        self.write("plugins/task-janitor/skills/t/SKILL.md", "five words in this file\n")
        git(self.dir, "add", "-A")
        git(self.dir, "commit", "-q", "-m", "base")
        git(self.dir, "update-ref", "refs/remotes/origin/main", "HEAD")
        git(self.dir, "checkout", "-q", "-b", "feature")

    def write(self, name, text):
        (self.dir / name).parent.mkdir(parents=True, exist_ok=True)
        (self.dir / name).write_text(text)

    def commit_feature(self):
        self.write("plugins/demo/skills/demo/SKILL.md", "one four five\nsix\n")
        self.write("plugins/demo/new.md", "red green\n")
        self.write("plugins/demo/tool.py", "x = 1\n")
        (self.dir / "plugins/demo/notes.md").unlink()
        git(self.dir, "add", "-A")
        git(self.dir, "commit", "-q", "-m", "feature")

    def run_script(self, *args):
        proc = subprocess.run([sys.executable, "-I", str(SCRIPT), *args], cwd=self.dir, capture_output=True,
                              text=True, timeout=120)
        return proc.stdout + proc.stderr, proc.returncode


class Counts(PrCounts):
    def test_counts_added_and_removed_words_and_files(self):
        self.commit_feature()
        out, rc = self.run_script("feature")
        self.assertEqual(rc, 0, out)
        self.assertEqual(out.splitlines(), [
            "files changed: 4",
            "lines: 2 before, 4 after, +2",
            "words: 5 before, 9 after, +4",
            "md_words: 5 before, 6 after, +1",
        ])

    def test_md_words_leaves_out_the_excluded_plugin(self):
        out, rc = self.run_script("main")
        self.assertEqual(rc, 0, out)
        self.assertEqual(out.splitlines()[-1], "md_words: 5 before, 5 after, +0")
        self.assertIn("files changed: 0", out)

    def test_a_missing_branch_refuses_with_a_fixed_line(self):
        out, rc = self.run_script("no-such-branch-here")
        self.assertEqual(rc, 1)
        self.assertEqual(out, "ERR:branch\n")
        self.assertNotIn("no-such-branch-here", out)

    def test_bad_arguments_refuse_and_are_not_echoed(self):
        for args in (("feature", "extra"), ("-x",), ("a..b",), ()):
            out, rc = self.run_script(*args)
            self.assertEqual((out, rc), ("ERR:usage\n", 1), args)

    def test_no_origin_main_refuses(self):
        git(self.dir, "update-ref", "-d", "refs/remotes/origin/main")
        out, rc = self.run_script("feature")
        self.assertEqual((out, rc), ("ERR:base\n", 1))

    def test_script_only_reads_and_uses_the_standard_library(self):
        text = SCRIPT.read_text()
        for verb in ("push", "fetch", "commit", "update-ref", "reset", "checkout", "merge", "config", "clean"):
            self.assertNotIn(f'"{verb}"', text)
        imports = set(re.findall(r"^(?:import|from) (\w+)", text, re.M))
        self.assertLessEqual(imports, {"json", "re", "subprocess", "sys"})


if __name__ == "__main__":
    unittest.main()
