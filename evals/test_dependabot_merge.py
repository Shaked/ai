import contextlib
import importlib.util
import io
import os
import pathlib
import unittest
from unittest import mock

PATH = pathlib.Path(__file__).resolve().parent.parent / ".github/actions/dependabot-merge/merge.py"
SPEC = importlib.util.spec_from_file_location("dependabot_merge", PATH)
merge = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(merge)

REPO = "Shaked/app"


def check(name, result="success", id=1, title=""):
    done = result != "pending"
    return {
        "id": id,
        "name": name,
        "status": "completed" if done else "in_progress",
        "conclusion": result if done else None,
        "output": {"title": title},
    }


def pull(number=1, **changes):
    found = {
        "number": number,
        "title": f"Bump {number}",
        "user": {"login": merge.BOT},
        "head": {"sha": f"sha{number}", "repo": {"full_name": REPO}},
        "base": {"ref": "main"},
        "draft": False,
        "labels": [],
        "mergeable": True,
        "commits": [{"sha": f"sha{number}", "author": {"login": merge.BOT}, "committer": {"login": "web-flow"}, "commit": {"verification": {"verified": True}}}],
        "files": [{"filename": "uv.lock"}],
        "checks": [check("test")],
    }
    return {**found, **changes}


class Fake:
    def __init__(self, pulls, main=()):
        self.pulls = {p["number"]: p for p in pulls}
        self.main = list(main)
        self.writes = []

    def __call__(self, path, method="GET", **fields):
        if method != "GET":
            self.writes.append((path.removeprefix(f"repos/{REPO}/"), fields))
            return None
        path = path.removeprefix(f"repos/{REPO}/").split("?")[0]
        parts = path.split("/")
        if path == "pulls":
            return list(self.pulls.values())
        if parts[0] == "pulls":
            found = self.pulls[int(parts[1])]
            return found[parts[2]] if len(parts) == 3 else found
        if path == "commits/main":
            return {"sha": "mainsha"}
        if parts[2] == "status":
            return {"statuses": []}
        sha = parts[1]
        return {"check_runs": self.main if sha == "mainsha" else self.pulls[int(sha[3:])]["checks"]}


def run(fake, **env):
    env = {"GITHUB_REPOSITORY": REPO, "BRANCH": "main", "CHECKS": "test", "GITHUB_JOB": "merge", **env}
    out = io.StringIO()
    with mock.patch.object(merge, "gh", fake), mock.patch.dict(os.environ, env, clear=True):
        with contextlib.redirect_stdout(out):
            merge.main()
    return out.getvalue()


class DependabotMerge(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.object(merge.time, "sleep")
        patch.start()
        self.addCleanup(patch.stop)

    def stays(self, found, main=(), **env):
        fake = Fake([found], main)
        out = run(fake, **env)
        self.assertEqual(fake.writes, [], out)
        return out

    def test_merges_the_oldest_at_its_head_and_starts_the_workflows(self):
        fake = Fake([pull(1), pull(2)], [check("test")])
        run(fake, AFTER="deploy.yml\nci.yml\n")
        self.assertEqual(
            fake.writes,
            [
                ("pulls/1/merge", {"sha": "sha1", "merge_method": "merge"}),
                ("actions/workflows/deploy.yml/dispatches", {"ref": "main"}),
                ("actions/workflows/ci.yml/dispatches", {"ref": "main"}),
            ],
        )

    def test_a_waiting_pull_request_does_not_hold_the_next(self):
        fake = Fake([pull(1, checks=[check("test", "failure")]), pull(2)])
        run(fake)
        self.assertEqual(fake.writes[0][0], "pulls/2/merge")

    def test_checks_that_do_not_prove_it(self):
        for checks in (
            [],
            [check("lint")],
            [check("test", "skipped")],
            [check("test (linux)"), check("test (mac)", "skipped")],
            [check("test", "pending")],
            [check("test"), check("e2e", "failure")],
            [check("test"), check("e2e", "cancelled")],
            [check("test"), check("e2e", "pending")],
        ):
            with self.subTest(checks=checks):
                self.stays(pull(checks=checks))

    def test_a_skipped_check_does_not_block(self):
        fake = Fake([pull(checks=[check("test"), check("notify", "skipped")])])
        run(fake)
        self.assertEqual(len(fake.writes), 1)

    def test_an_allowed_failure_only_with_its_title(self):
        allow = "Codex review = Codex has not reviewed"
        silent = pull(checks=[check("test"), check("Codex review", "failure", title="Codex has not reviewed 1a2b")])
        finding = pull(checks=[check("test"), check("Codex review", "failure", title="1 blocking finding")])
        self.stays(silent)
        self.stays(finding, ALLOW=allow)
        fake = Fake([silent])
        run(fake, ALLOW=allow)
        self.assertEqual(len(fake.writes), 1)

    def test_pull_requests_that_are_not_only_dependabots(self):
        github = {"login": "web-flow"}
        amended = {"sha": "x", "author": {"login": merge.BOT}, "committer": {"login": "claude"}, "commit": {"verification": {"verified": True}}}
        person = {"sha": "x", "author": {"login": "Shaked"}, "committer": github, "commit": {"verification": {"verified": True}}}
        unsigned = {"sha": "x", "author": {"login": merge.BOT}, "committer": github, "commit": {"verification": {"verified": False}}}
        for change in (
            {"user": {"login": "someone"}},
            {"head": {"sha": "sha1", "repo": {"full_name": "else/app"}}},
            {"head": {"sha": "sha1", "repo": None}},
            {"base": {"ref": "next"}},
            {"draft": True},
            {"labels": [{"name": "hold"}]},
            {"mergeable": False},
            {"mergeable": None},
            {"commits": [person]},
            {"commits": [unsigned]},
            {"commits": [amended]},
        ):
            with self.subTest(change=change):
                self.stays(pull(**change))

    def test_files_that_no_check_proves(self):
        for name in (".github/workflows/ci.yml", "Dockerfile", "image/Dockerfile", "docker-compose.yml", "compose.yaml"):
            with self.subTest(name=name):
                self.stays(pull(files=[{"filename": "uv.lock"}, {"filename": name}]))

    def test_waits_while_the_default_branch_is_red_or_busy(self):
        self.assertIn("deploy is failure", self.stays(pull(), [check("deploy", "failure")]))
        self.stays(pull(), [check("deploy", "pending")])

    def test_the_newest_run_on_the_default_branch_counts_and_its_own_does_not(self):
        fake = Fake([pull()], [check("deploy", id=9), check("deploy", "failure", id=3), check("merge", "pending", id=10)])
        run(fake)
        self.assertEqual(len(fake.writes), 1)

    def test_a_failed_update_job_of_dependabot_does_not_hold_the_default_branch(self):
        fake = Fake([pull()], [check("Dependabot", "failure"), check("update-uv-graph", "pending")])
        run(fake)
        self.assertEqual(len(fake.writes), 1)

    def test_asks_again_while_github_does_not_know(self):
        answers = iter([None, RuntimeError("502"), True])

        def attempt():
            answer = next(answers)
            if isinstance(answer, Exception):
                raise answer
            return answer

        self.assertIs(merge.retry(attempt), True)
        with self.assertRaises(RuntimeError):
            merge.retry(mock.Mock(side_effect=RuntimeError("404")))

    def test_dry_run_changes_nothing(self):
        self.assertIn("would merge #1", self.stays(pull(), DRY_RUN="true"))

    def test_bad_settings_stop_the_run(self):
        for env in ({"CHECKS": " \n"}, {"ALLOW": "Codex review"}):
            with self.subTest(env=env), self.assertRaises(SystemExit):
                run(Fake([pull()]), **env)


if __name__ == "__main__":
    unittest.main()
