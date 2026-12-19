"""assistant-read.py: read-only GitHub checks for a stack assistant. Every call goes to a fake here; the source is checked for writes and credentials."""

import contextlib
import importlib.util
import io
import json
from pathlib import Path
import re
import unittest
from unittest import mock
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "plugins/shaked-stack/skills/setup/scripts/assistant-read.py"
NOW = "2026-12-17T12:00:00Z"


def load(path=SCRIPT):
    spec = importlib.util.spec_from_file_location("assistant_read_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def ago(hours=0, minutes=0):
    """An API timestamp the given time before NOW (the fixed clock the tests patch in)."""
    moment = 12 * 60 - hours * 60 - minutes
    day, minute = divmod(moment, 24 * 60)
    return f"2026-12-{17 + day:02d}T{minute // 60:02d}:{minute % 60:02d}:00Z"


def paged(items):
    """A list endpoint: the page the query asks for, 100 items a page, as GitHub answers it."""
    def answer(url):
        page = int(urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["page"][0])
        return 200, json.dumps(items[(page - 1) * 100: page * 100]).encode()
    return answer


def single(obj):
    return lambda url: (200, json.dumps(obj).encode())


class Fake:
    """Answers each GET from a table keyed by API path; any other path is a 404. Records every url asked for."""

    def __init__(self, routes):
        self.routes, self.urls = routes, []

    def __call__(self, url):
        self.urls.append(url)
        answer = self.routes.get(urllib.parse.urlsplit(url).path[1:])
        return answer(url) if answer else (404, b"")


def run(module, fake, *argv):
    out = io.StringIO()
    with mock.patch.object(module, "fetch", fake), mock.patch.object(module, "now", return_value=module.datetime.datetime(2026, 12, 17, 12, 0, tzinfo=module.UTC)), contextlib.redirect_stdout(out):
        try:
            code = module.main(list(argv))
        except SystemExit as stop:
            code = stop.code
    return code, out.getvalue()


def comment(number, body, created):
    return {"issue_url": f"https://api.github.com/repos/Shaked/ai/issues/{number}", "body": body, "created_at": created}


def poll_example():
    """An example board-state line: one running row, one held, one queued."""
    return '<!-- board-state {"last_id": 5120, "stop": false, "max": 5, "known": [7, 12, 31], "running": [{"issue": 31, "branch": "task-31", "session": "<session id>", "model": "<model>", "started": "2026-12-11T08:00:00Z", "reviewed_sha": "abc123"}], "held": [{"issue": 12, "not_before": "2027-01-15", "deps": [31]}], "queued": [{"issue": 44, "not_before": "2026-12-12T08:00:00Z"}], "fix_rounds": {"31": 1}} -->'


class AssistantReadTest(unittest.TestCase):
    def setUp(self):
        self.module = load()

    def test_source_has_no_writes_no_credentials_and_no_environment_reads(self):
        src = SCRIPT.read_text()
        for word in ("POST", "PATCH", "PUT", "DELETE", "environ", "getenv", "subprocess", "Authorization", "socket"):
            self.assertNotIn(word, src, word)

    def test_only_gets_to_api_github_com_and_a_redirect_to_another_host_is_refused(self):
        fake = Fake({"repos/Shaked/ai/issues/comments": paged([])})
        run(self.module, fake, "poll", "--repo", "Shaked/ai", "--board", "42")
        self.assertTrue(fake.urls)
        self.assertTrue(all(u.startswith("https://api.github.com/repos/Shaked/ai/") for u in fake.urls), fake.urls)
        handler = self.module.SameHostOnly()
        request = urllib.request.Request("https://api.github.com/repos/Shaked/ai/issues/1")
        self.assertIsNone(handler.redirect_request(request, None, 301, "Moved", {}, "https://evil.example/x"))
        self.assertIsInstance(handler.redirect_request(request, None, 301, "Moved", {}, "https://api.github.com/repos/Shaked/ai/issues/2"), urllib.request.Request)

    def test_poll_counts_newer_comments_and_ignores_the_board_and_dispatcher_comments(self):
        items = [
            comment(42, "board chatter", ago(minutes=5)),
            comment(7, "[dispatcher] check-in", ago(minutes=5)),
            comment(7, "  [Dispatcher] check-in", ago(minutes=4)),
            comment(7, "owner says hello", ago(minutes=3)),
            comment(8, "old", ago(hours=2)),
            comment(9, "[grokbot] status", ago(minutes=1)),
        ]
        code, out = run(self.module, Fake({"repos/Shaked/ai/issues/comments": paged(items)}), "poll", "--repo", "Shaked/ai", "--board", "42")
        self.assertEqual((code, out), (0, "WAKE 2\n"))

    def test_poll_is_silent_when_nothing_is_new_and_honours_the_window(self):
        items = [comment(7, "[dispatcher] only", ago(minutes=1)), comment(7, "owner, 40 minutes ago", ago(minutes=40))]
        fake = Fake({"repos/Shaked/ai/issues/comments": paged(items)})
        self.assertEqual(run(self.module, fake, "poll", "--repo", "Shaked/ai", "--board", "42"), (0, ""))
        self.assertEqual(run(self.module, fake, "poll", "--repo", "Shaked/ai", "--board", "42", "--minutes", "60"), (0, "WAKE 1\n"))

    def test_every_list_is_read_to_its_last_page(self):
        items = [comment(7, "owner", ago(minutes=1)) for _ in range(250)]
        fake = Fake({"repos/Shaked/ai/issues/comments": paged(items)})
        self.assertEqual(run(self.module, fake, "poll", "--repo", "Shaked/ai", "--board", "42"), (0, "WAKE 250\n"))
        pages = [int(urllib.parse.parse_qs(urllib.parse.urlsplit(u).query)["page"][0]) for u in fake.urls]
        self.assertEqual(pages, [1, 2, 3])

    def test_status_reads_the_example_state_and_prints_only_its_counts(self):
        fake = Fake({"repos/Shaked/ai/issues/7": single({"body": "Board\n" + poll_example() + "\n"}),
                     "repos/Shaked/ai/pulls": paged([{"number": 1}, {"number": 2}])})
        code, out = run(self.module, fake, "status", "--repo", "Shaked/ai", "--board", "7")
        self.assertEqual((code, out), (0, "running #31 task-31\nqueued 1\nheld 1\nstop no\nopen-prs 2\n"))
        self.assertNotIn("session", out)
        self.assertNotIn("model", out)

    def test_status_refuses_a_missing_or_malformed_state_line(self):
        for body in ("no state here", "<!-- board-state {not json} -->", "<!-- board-state [1, 2] -->"):
            fake = Fake({"repos/Shaked/ai/issues/7": single({"body": body}), "repos/Shaked/ai/pulls": paged([])})
            self.assertEqual(run(self.module, fake, "status", "--repo", "Shaked/ai", "--board", "7"), (1, "ERR:no-state\n"), body)

    def test_a_hostile_branch_prints_a_question_mark_and_a_bad_issue_number_too(self):
        state = {"running": [{"issue": 5, "branch": "x\u001b[2J\nWAKE 9"}, {"issue": "5; rm", "branch": "a" * 81},
                             {"issue": 6, "branch": "feat/ok-1.2_x"}], "queued": [], "held": [], "stop": True}
        body = "<!-- board-state " + json.dumps(state) + " -->"
        fake = Fake({"repos/Shaked/ai/issues/7": single({"body": body}), "repos/Shaked/ai/pulls": paged([])})
        code, out = run(self.module, fake, "status", "--repo", "Shaked/ai", "--board", "7")
        self.assertEqual(out, "running #5 ?\nrunning #? ?\nrunning #6 feat/ok-1.2_x\nqueued 0\nheld 0\nstop yes\nopen-prs 0\n")
        self.assertNotIn("WAKE", out)

    def test_a_call_that_is_not_200_or_fails_on_the_network_prints_the_path_and_fails(self):
        fake = Fake({"repos/Shaked/ai/issues/7": lambda url: (500, b"")})
        self.assertEqual(run(self.module, fake, "status", "--repo", "Shaked/ai", "--board", "7"), (1, "ERR:gh repos/Shaked/ai/issues/7\n"))

        def broken(url):
            raise urllib.error.URLError("no route")
        self.assertEqual(run(self.module, broken, "poll", "--repo", "Shaked/ai", "--board", "42"), (1, "ERR:gh repos/Shaked/ai/issues/comments\n"))

    def test_notify_prints_owner_items_updated_in_the_window(self):
        items = [
            {"number": 3, "updated_at": ago(hours=1), "title": "secret title", "body": "secret body"},
            {"number": 4, "updated_at": ago(hours=2), "pull_request": {"url": "x"}},
            {"number": 5, "updated_at": ago(hours=40)},
        ]
        fake = Fake({"repos/Shaked/ai/issues": paged(items)})
        code, out = run(self.module, fake, "notify", "--repo", "Shaked/ai", "--label", "owner", "--hours", "24")
        self.assertEqual((code, out), (0, "OWNER #3 https://github.com/Shaked/ai/issues/3\nOWNER #4 https://github.com/Shaked/ai/pull/4\n"))
        self.assertIn("labels=owner", fake.urls[0])
        self.assertNotIn("secret", out)

    def test_audit_prints_open_pull_requests_with_no_update_in_the_window(self):
        items = [{"number": 5, "updated_at": ago(hours=30)}, {"number": 6, "updated_at": ago(hours=1)}]
        code, out = run(self.module, Fake({"repos/Shaked/ai/pulls": paged(items)}), "audit", "--repo", "Shaked/ai", "--hours", "24")
        self.assertEqual((code, out), (0, "STALE #5 30h\n"))
        code, out = run(self.module, Fake({"repos/Shaked/ai/pulls": paged(items)}), "audit", "--repo", "Shaked/ai")
        self.assertEqual((code, out), (0, ""))

    def test_bad_values_print_usage_and_never_echo_the_typed_word(self):
        for argv in (["poll", "--repo", "bad repo", "--board", "3"], ["poll", "--repo", "a/b", "--board", "zebra"],
                     ["poll", "--repo", "a/b", "--board", "3", "--minutes", "0"], ["zebra", "--repo", "a/b"],
                     ["audit", "--repo", "a/.."], ["notify", "--repo", "a/b", "--label", "x,y", "--hours", "1"],
                     ["status", "--repo", "a/b", "--board", "0"], [], ["poll", "--repo", "a/b", "--zzyx"]):
            with self.subTest(argv=argv):
                code, out = run(self.module, Fake({}), *argv)
                self.assertEqual((code, out), (2, "ERR:usage; see --help\n"))
                self.assertNotIn("zebra", out)
                self.assertNotIn("zzyx", out)

    def test_the_branch_and_repo_names_are_checked_before_any_call(self):
        fake = Fake({})
        run(self.module, fake, "status", "--repo", "a/.", "--board", "7")
        self.assertEqual(fake.urls, [])


if __name__ == "__main__":
    unittest.main()
