"""Run the task-janitor tests (plugins/task-janitor scripts) with node's built-in runner. No network, no packages."""

import os
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
TESTS = ROOT / "evals" / "task-janitor" / "tests"
PROJECT = ROOT / "plugins" / "task-janitor" / "fixtures" / "project"


class TaskJanitorScripts(unittest.TestCase):
    def test_node_tests(self):
        self.assertTrue(shutil.which("node"), "node 20 or later is needed to run the janitor scripts")
        env = {**os.environ, "CLAUDE_PROJECT_DIR": str(PROJECT)}
        files = sorted(str(path) for path in TESTS.glob("*.test.mjs"))
        done = subprocess.run(["node", "--test", *files], env=env, capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(done.returncode, 0, done.stdout[-4000:] + done.stderr[-2000:])


if __name__ == "__main__":
    unittest.main()
