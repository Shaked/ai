"""scripts/runner-fallback.py against a stand-in for GitHub's API."""

import importlib.util
import io
import re
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("runner_fallback", ROOT / "scripts/runner-fallback.py")
fallback = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fallback)

OWN = ["self-hosted", "linux"]


class GitHub:
    def __init__(self):
        self.repos = [{"full_name": "o/secret-name", "private": True, "archived": False}]
        self.online = [True]  # one answer for each look, the last one repeats
        self.variable = None
        self.runs = {}
        self.calls = []
        self.refuse_variable = False

    def add_run(self, number, status="queued", labels=OWN, event="push", conclusion=None, jobs=None):
        job = {"status": status, "labels": labels, "conclusion": conclusion, "steps": [], "runner_id": 0}
        self.runs[number] = {
            "id": number, "status": status, "conclusion": conclusion, "event": event, "workflow_id": 1,
            "head_branch": "main", "jobs": jobs or [job],
        }

    def call(self, method, path, body=None):
        if method != "GET":
            self.calls.append((method, re.sub(r"^/repos/o/secret-name/actions/", "", path), (body or {}).get("value")))
        if path.startswith("/installation/repositories"):
            return {"repositories": self.repos}
        if "/actions/runners" in path:
            if "broken" in path:
                raise fallback.ApiError(503)
            up = self.online.pop(0) if len(self.online) > 1 else self.online[0]
            return {"runners": [{"status": "online" if up else "offline", "labels": [{"name": n} for n in OWN]}]}
        if "/actions/variables" in path:
            if self.refuse_variable:
                raise fallback.ApiError(403)
            if method == "GET":
                if self.variable is None:
                    raise fallback.ApiError(404)
                return {"value": self.variable}
            self.variable = None if method == "DELETE" else body["value"]
            return None
        if "/runs?event=push" in path:
            return {"workflow_runs": [r for r in self.runs.values() if r["event"] == "push"]}
        if match := re.search(r"/actions/runs\?status=(\w+)", path):
            wanted = match[1]
            return {"workflow_runs": [r for r in self.runs.values() if wanted in (r["status"], r["conclusion"])]}
        run = self.runs[int(re.search(r"/runs/(\d+)", path)[1])]
        if "/jobs" in path:
            return {"jobs": run["jobs"]}
        if path.endswith("/cancel"):
            run.update(status="completed", conclusion="cancelled")
        if path.endswith(("/rerun", "/rerun-failed-jobs")):
            run.update(status="queued", conclusion=None)
        return run


class RunnerFallbackTest(unittest.TestCase):
    def setUp(self):
        self.github = GitHub()

    def run_once(self):
        out = io.StringIO()
        with (
            mock.patch.object(fallback, "call", self.github.call),
            mock.patch.object(fallback.time, "sleep"),
            redirect_stdout(out),
        ):
            code = fallback.main()
        self.assertNotIn("secret-name", out.getvalue())
        return code, out.getvalue()

    def test_online_changes_nothing(self):
        self.github.add_run(1)
        self.assertEqual(self.run_once(), (0, "Done.\n"))
        self.assertEqual(self.github.calls, [])

    def test_a_short_gap_between_two_jobs_changes_nothing(self):
        self.github.online = [False, False, True]
        self.run_once()
        self.assertEqual(self.github.calls, [])

    def test_offline_switches_and_moves_the_waiting_run(self):
        self.github.online = [False]
        self.github.add_run(1)
        self.run_once()
        self.assertEqual(self.github.calls, [
            ("POST", "variables", "github"), ("POST", "runs/1/cancel", None), ("POST", "runs/1/rerun", None),
        ])

    def test_a_run_that_has_started_is_left_alone(self):
        self.github.online = [False]
        done = {"status": "completed", "labels": OWN, "conclusion": "success", "steps": [{}], "runner_id": 3}
        waits = {"status": "queued", "labels": OWN, "conclusion": None, "steps": [], "runner_id": 0}
        self.github.add_run(1, jobs=[done, waits])
        self.run_once()
        self.assertEqual(self.github.calls, [("POST", "variables", "github")])

    def test_only_the_newest_push_runs_again(self):
        self.github.online = [False]
        self.github.add_run(1)
        self.github.add_run(2)
        self.github.add_run(3, event="pull_request")
        self.run_once()
        runs = [path for _, path, _ in self.github.calls if path.startswith("runs")]
        self.assertEqual(runs, ["runs/1/cancel", "runs/2/cancel", "runs/2/rerun", "runs/3/cancel", "runs/3/rerun"])

    def test_back_online_removes_the_variable(self):
        for state in ("github", "refused"):
            with self.subTest(state):
                self.github.variable = state
                self.run_once()
                self.assertIsNone(self.github.variable)

    def test_a_refusal_sends_the_jobs_back_to_the_own_runners(self):
        self.github.online = [False]
        self.github.variable = "github"
        self.github.add_run(1, "completed", ["ubuntu-latest"], conclusion="failure")
        self.run_once()
        self.assertEqual(self.github.calls, [("PATCH", "variables/CI_FALLBACK", "refused"), ("POST", "runs/1/rerun-failed-jobs", None)])
        self.github.calls.clear()
        self.run_once()
        self.assertEqual(self.github.calls, [])

    def test_a_refused_run_starts_again_when_the_runners_return(self):
        self.github.variable = "github"
        self.github.add_run(1, "completed", ["ubuntu-latest"], conclusion="failure")
        self.run_once()
        self.assertEqual(self.github.calls, [("DELETE", "variables/CI_FALLBACK", None), ("POST", "runs/1/rerun-failed-jobs", None)])

    def test_an_old_refused_push_does_not_run_after_a_newer_one(self):
        self.github.variable = "github"
        self.github.add_run(1, "completed", ["ubuntu-latest"], conclusion="failure")
        self.github.add_run(2, "completed", conclusion="success")
        self.run_once()
        self.assertEqual(self.github.calls, [("DELETE", "variables/CI_FALLBACK", None)])

    def test_a_skipped_job_does_not_stop_the_move(self):
        self.github.online = [False]
        skipped = {"status": "completed", "labels": [], "conclusion": "skipped", "steps": [], "runner_id": 0}
        waits = {"status": "queued", "labels": OWN, "conclusion": None, "steps": [], "runner_id": 0}
        self.github.add_run(1, jobs=[skipped, waits])
        self.run_once()
        self.assertIn(("POST", "runs/1/rerun", None), self.github.calls)

    def test_a_real_test_failure_is_no_refusal(self):
        self.github.online = [False]
        self.github.variable = "github"
        job = {"status": "completed", "labels": ["ubuntu-latest"], "conclusion": "failure", "steps": [{}], "runner_id": 5}
        self.github.add_run(1, "completed", conclusion="failure", jobs=[job])
        self.run_once()
        self.assertEqual(self.github.calls, [])

    def test_a_public_repository_is_skipped(self):
        self.github.online = [False]
        self.github.repos[0]["private"] = False
        self.assertEqual(self.run_once(), (0, "Done.\n"))

    def test_a_failed_look_does_not_stop_the_other_repositories(self):
        self.github.online = [False]
        self.github.repos.insert(0, {"full_name": "o/broken", "private": True, "archived": False})
        code, out = self.run_once()
        self.assertEqual((code, self.github.variable), (1, "github"))
        self.assertIn("GitHub answered 503", out)

    def test_the_log_is_the_same_online_and_offline(self):
        online = self.run_once()
        self.github.online = [False]
        self.assertEqual(self.run_once(), online)

    def test_an_unexpected_error_shows_no_detail(self):
        self.github.repos = [{"full_name": "o/secret-name"}]
        code, out = self.run_once()
        self.assertEqual(code, 1)
        self.assertNotIn("Traceback", out)

    def test_an_error_fails_the_run_without_the_name(self):
        self.github.refuse_variable = True
        self.assertEqual(self.run_once(), (1, "::error::GitHub answered 403\nDone.\n"))


if __name__ == "__main__":
    unittest.main()
