"""Offline checks for the pr-workflow helper: a stub `gh`, temporary git repositories, no network, no secrets."""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "plugins/pr-workflow/skills/pr-workflow/scripts/agent-pr.sh"
GH_STUB = '#!/bin/sh\nprintf "%s\\n" "$@" > "$GH_LOG"\necho "https://github.com/o/r/pull/1"\n'


def clean_env():
    """The caller's environment without any GIT_* key, so a git hook cannot point these tests at its own repository."""
    return {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


def git(cwd, *args):
    env = {**clean_env(), "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, env=env)


class AgentPr(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.remote = self.tmp / "remote.git"
        self.work = self.tmp / "work"
        git(self.tmp, "init", "-q", "--bare", "-b", "main", str(self.remote))
        git(self.tmp, "clone", "-q", str(self.remote), str(self.work))
        (self.work / "a.txt").write_text("a\n")
        git(self.work, "add", "a.txt")
        git(self.work, "commit", "-q", "-m", "init")
        git(self.work, "push", "-q", "origin", "HEAD:main")
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        (self.bin / "gh").write_text(GH_STUB)
        (self.bin / "gh").chmod(0o755)
        self.log = self.tmp / "gh.log"

    def run_helper(self, *args, env=None):
        base = {k: v for k, v in clean_env().items() if k not in ("AGENT_PR_REPO", "CLAUDE_PROJECT_DIR")}
        base.update(PATH=f"{self.bin}:{base['PATH']}", GH_LOG=str(self.log), **(env or {}))
        done = subprocess.run(["bash", str(SCRIPT), *args], cwd=self.work, env=base, capture_output=True, text=True)
        return done.returncode, done.stdout + done.stderr

    def stack(self, text):
        (self.work / ".claude").mkdir(exist_ok=True)
        (self.work / ".claude/stack.json").write_text(text)

    def test_repo_order(self):
        git(self.work, "remote", "set-url", "origin", "https://x-token@github.com/from/origin.git")
        self.assertEqual(self.run_helper("repo"), (0, "from/origin\n"))
        self.stack(json.dumps({"repo": "from/config"}))
        self.assertEqual(self.run_helper("repo"), (0, "from/config\n"))
        self.assertEqual(self.run_helper("repo", env={"AGENT_PR_REPO": "from/env"}), (0, "from/env\n"))

    def test_missing_key_falls_through_to_origin(self):
        git(self.work, "remote", "set-url", "origin", "git@github.com:from/origin.git")
        self.stack("{}")
        self.assertEqual(self.run_helper("repo"), (0, "from/origin\n"))

    def test_broken_config_and_bad_name_stop(self):
        for text in ("not json", '{"repo": 5}', "[]"):
            self.stack(text)
            code, out = self.run_helper("repo")
            self.assertEqual(code, 1, text)
            self.assertIn("stack.json", out)
        self.stack("{}")
        code, out = self.run_helper("repo", env={"AGENT_PR_REPO": "no-slash"})
        self.assertEqual(code, 1)
        self.assertIn("owner/name", out)

    def test_no_repository_never_prints_the_url(self):
        git(self.work, "remote", "set-url", "origin", "https://secret-token@example.com/x/y.git")
        code, out = self.run_helper("repo")
        self.assertEqual(code, 1)
        self.assertNotIn("secret-token", out)

    def test_branch_then_push_sets_upstream(self):
        code, out = self.run_helper("branch", "task-1")
        self.assertEqual(code, 0, out)
        self.assertIn("on task-1", out)
        (self.work / "b.txt").write_text("b\n")
        self.assertEqual(self.run_helper("push")[0], 1, "uncommitted changes")
        git(self.work, "add", "b.txt")
        git(self.work, "commit", "-q", "-m", "feat: b")
        code, out = self.run_helper("push")
        self.assertEqual(code, 0, out)
        self.assertIn("task-1...origin/task-1", out)

    def test_push_refuses_main(self):
        code, out = self.run_helper("push")
        self.assertEqual(code, 1)
        self.assertIn("refusing to push main", out)

    def test_pr_uses_rest_api(self):
        body = self.tmp / "body.md"
        body.write_text("Summary\n")
        git(self.work, "checkout", "-q", "-b", "task-2")
        code, out = self.run_helper("pr", "feat: two", str(body), env={"AGENT_PR_REPO": "o/r"})
        self.assertEqual((code, out), (0, "https://github.com/o/r/pull/1\n"))
        args = self.log.read_text().split()
        self.assertEqual(args[:2], ["api", "repos/o/r/pulls"])
        self.assertIn("head=task-2", args)
        self.assertIn("base=main", args)
        self.assertNotIn("graphql", " ".join(args))
        self.assertEqual(self.run_helper("pr", "t", str(self.tmp / "none.md"), env={"AGENT_PR_REPO": "o/r"})[0], 1)

    def test_checks_reads_the_commit(self):
        sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.work, capture_output=True, text=True).stdout.strip()
        code, _ = self.run_helper("checks", env={"AGENT_PR_REPO": "o/r"})
        self.assertEqual(code, 0)
        self.assertEqual(self.log.read_text().split()[:3],
                         ["api", "--paginate", f"repos/o/r/commits/{sha}/check-runs?per_page=100"])

    def test_checks_refuses_options_as_a_commit(self):
        for arg in ("--all", "--help", "-q"):
            self.log.unlink(missing_ok=True)
            code, _ = self.run_helper("checks", arg, env={"AGENT_PR_REPO": "o/r"})
            self.assertNotEqual(code, 0, arg)
            self.assertFalse(self.log.exists(), f"{arg} reached gh")

    def test_repo_name_cannot_climb(self):
        for name in ("../..", "./.", "a/..", "../x", "a..b/c", ".hidden/x", "o/.", "o/..", "o/a..b"):
            code, out = self.run_helper("repo", env={"AGENT_PR_REPO": name})
            self.assertEqual(code, 1, name)
            self.assertIn("owner/name", out)
        self.assertEqual(self.run_helper("repo", env={"AGENT_PR_REPO": "o.k/r_1-2"}), (0, "o.k/r_1-2\n"))

    def test_repo_name_may_start_with_a_dot(self):
        self.assertEqual(self.run_helper("repo", env={"AGENT_PR_REPO": "x/.hidden"}), (0, "x/.hidden\n"))
        self.assertEqual(self.run_helper("repo", env={"AGENT_PR_REPO": "o/.github"}), (0, "o/.github\n"))
        git(self.work, "remote", "set-url", "origin", "git@github.com:o/.github.git")
        self.assertEqual(self.run_helper("repo"), (0, "o/.github\n"))

    def test_git_environment_is_dropped(self):
        os.environ["GIT_DIR"] = str(self.tmp / "elsewhere")
        self.addCleanup(os.environ.pop, "GIT_DIR", None)
        code, out = self.run_helper("checks", env={"AGENT_PR_REPO": "o/r"})
        self.assertEqual(code, 0, out)
        git(self.work, "status")

    def test_base_branch_defaults_to_main(self):
        code, out = self.run_helper("branch", "task-base")
        self.assertEqual(code, 0, out)
        self.assertIn("from origin/main", out)
        body = self.tmp / "body.md"
        body.write_text("Summary\n")
        self.assertEqual(self.run_helper("pr", "t", str(body), env={"AGENT_PR_REPO": "o/r"})[0], 0)
        self.assertIn("base=main", self.log.read_text().split())

    def test_base_branch_comes_from_agent_pr_base(self):
        git(self.work, "push", "-q", "origin", "HEAD:refs/heads/develop")
        base = {"AGENT_PR_BASE": "develop"}
        code, out = self.run_helper("branch", "task-dev", env=base)
        self.assertEqual(code, 0, out)
        self.assertIn("from origin/develop", out)
        body = self.tmp / "body.md"
        body.write_text("Summary\n")
        self.assertEqual(self.run_helper("pr", "t", str(body), env={**base, "AGENT_PR_REPO": "o/r"})[0], 0)
        self.assertIn("base=develop", self.log.read_text().split())
        self.assertNotIn("base=main", self.log.read_text().split())

    def test_base_branch_works_in_a_single_branch_clone(self):
        git(self.work, "push", "-q", "origin", "HEAD:refs/heads/develop")
        git(self.work, "config", "remote.origin.fetch", "+refs/heads/main:refs/remotes/origin/main")
        git(self.work, "update-ref", "-d", "refs/remotes/origin/develop")
        code, out = self.run_helper("branch", "task-single", env={"AGENT_PR_BASE": "develop"})
        self.assertEqual(code, 0, out)
        self.assertIn("from origin/develop", out)

    def test_push_refuses_the_base_branch_and_main(self):
        git(self.work, "push", "-q", "origin", "HEAD:refs/heads/develop")
        git(self.work, "checkout", "-q", "-b", "develop", "origin/develop")
        code, out = self.run_helper("push", env={"AGENT_PR_BASE": "develop"})
        self.assertEqual(code, 1)
        self.assertIn("refusing to push develop", out)
        git(self.work, "checkout", "-q", "main")
        code, out = self.run_helper("push", env={"AGENT_PR_BASE": "develop"})
        self.assertEqual(code, 1)
        self.assertIn("refusing to push main", out)

    def test_base_branch_must_be_a_branch_name(self):
        for bad in ("-x", "--upload-pack=y", "a/../b", "a b"):
            code, out = self.run_helper("branch", "task-bad", env={"AGENT_PR_BASE": bad})
            self.assertEqual(code, 1, repr(bad))
            self.assertIn("AGENT_PR_BASE", out)

    def test_usage_on_unknown_command(self):
        code, out = self.run_helper("merge")
        self.assertEqual(code, 1)
        self.assertIn("agent-pr.sh branch", out)
        self.assertNotIn("merge <", out)


if __name__ == "__main__":
    unittest.main()
