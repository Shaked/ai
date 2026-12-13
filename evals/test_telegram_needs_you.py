"""Offline checks for needs_you.py, the actions transport of notify.py and the example workflows.

No network, no yaml library, no real secret.
"""

from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
import importlib.util
import io
import json
from pathlib import Path
import re
import shutil
import tempfile
import unittest

PLUGIN = Path(__file__).resolve().parents[1] / "plugins" / "telegram-updates"
SCRIPTS = PLUGIN / "skills" / "telegram-updates" / "scripts"
EXAMPLES = PLUGIN / "examples"
FIXTURES = PLUGIN / "fixtures"
ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ny, notify = load("needs_you"), load("notify")
TABLE = json.loads((FIXTURES / "needs_you.json").read_text())
# Class and skip-reason evals live under evals/ (AGENTS.md); they are checked by the same table.
TABLE["cases"] += json.loads((ROOT / "evals" / "telegram-updates" / "needs_you_classes.json").read_text())
APPS = json.loads((FIXTURES / "apps.json").read_text())
START = datetime.fromisoformat(TABLE["start"].replace("Z", "+00:00"))
LABELS = {"needsYou": "owner", "parked": "parked"}
# Fake secrets, built at runtime so no secret-shaped literal sits in the repository.
TOKEN = "1234567" + "89:" + "AAF" + "x" * 32
CHAT = "-100" + "9876543210"
GH_TOKEN = "gh" + "s_" + "Q" * 36
NOW = 1768478400  # 2026-01-15 12:00 UTC


def iso(minutes, base=START):
    return (base + timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")


def timeline(rows):
    out = []
    for i, row in enumerate(rows):
        if row[0] == "commented":
            out.append({"event": "commented", "created_at": iso(row[1]), "user": {"login": row[2]},
                        "body": row[3], "html_url": f"https://github.com/example/shop/issues/42#issuecomment-{i}"})
        else:
            actor = row[3] if len(row) > 3 else TABLE["owner"]  # null: the event has no actor
            out.append({"event": row[0], "created_at": iso(row[1]), "label": {"name": row[2]},
                        "actor": None if actor is None else {"login": actor}})
    return out


def item(case):
    data = {"state": case.get("state", "open"), "labels": [{"name": n} for n in case.get("labels", ["owner"])],
            "html_url": "https://github.com/example/shop/issues/42", "created_at": iso(-1),
            "user": {"login": case.get("author", TABLE["owner"])}, "body": case.get("body", ""),
            "title": "Checkout plan"}
    if case.get("pr"):
        data["pull_request"] = {}
    return data


def line(result):
    return f"send {result['ask']['text']}" if result["send"] else f"skip {result['reason']}"


class Decision(unittest.TestCase):
    def test_table(self):
        for case in TABLE["cases"]:
            with self.subTest(case=case["name"]):
                result = ny.needs_you(item(case), timeline(case["timeline"]), case.get("owner", TABLE["owner"]),
                                      TABLE["settle"], LABELS)
                self.assertEqual(line(result), case["want"])
                if result["send"]:
                    self.assertTrue(result["ask"]["url"].startswith("https://github.com/"))

    def test_table_covers_every_reason(self):
        wants = {case["want"].split(" ", 1)[0] if case["want"].startswith("send") else case["want"]
                 for case in TABLE["cases"]}
        for reason in ("closed", "label removed", "parked", "no open ask", "not owner-only", "answered",
                       "already announced"):
            self.assertIn(f"skip {reason}", wants)

    def test_owner_only_classes(self):
        samples = {"secret or login": "Paste the API key here?", "spending money": "Pay the $40 invoice?",
                   "deleting data": "Purge old backups?", "product behaviour": "Which region first?"}
        for name, ask in samples.items():
            with self.subTest(name=name):
                self.assertEqual(ny.owner_only_class(ask), name)
        self.assertIsNone(ny.owner_only_class("Which lint rule should CI use?"))
        self.assertIsNone(ny.owner_only_class("Delete the stale branch?"))

    def test_settle_changes_announced(self):
        rows = TABLE["cases"][0]["timeline"] + [["labeled", 20, "owner"]]
        args = (item({}), timeline(rows), TABLE["owner"])
        self.assertEqual(line(ny.needs_you(*args, 300, LABELS)), "skip already announced")
        self.assertEqual(line(ny.needs_you(*args, 3600, LABELS))[:4], "send")

    def test_answered_after_due_still_announced(self):
        ask = TABLE["cases"][0]["timeline"][0]
        rows = [ask, ["labeled", 1, "owner"], ["commented", 30, "stranger-1", "hi"], ["labeled", 40, "owner"]]
        self.assertEqual(line(ny.needs_you(item({}), timeline(rows), TABLE["owner"], 300, LABELS)),
                         "skip already announced")

    def test_hostile_text(self):
        footer = "\n---\n_Generated by [Claude Code](https://claude.ai/code)_"
        bodies = ["Why\ud800 now?" + footer, "‮evil? " + footer, "a\r\nb?" + footer, "x" * 70000 + "?" + footer,
                  "#" * 5000 + "?" + footer, "## " * 3000 + footer, None, 5, "[" * 65000 + "?" + footer, "[a](" * 16000 + footer]
        for body in bodies:
            with self.subTest(body=str(body)[:20]):
                rows = [{"event": "commented", "created_at": iso(0), "user": {"login": TABLE["owner"]}, "body": body}]
                text = line(ny.needs_you(item({}), rows, TABLE["owner"], 300, LABELS))
                self.assertRegex(text, r"^(send|skip) ")
                self.assertNotRegex(text, r"[\x00-\x1f\x7f-\x9f‮\ud800]")
                self.assertLessEqual(len(text), len("send ") + 120)

    def test_odd_timeline_rows(self):
        rows = [None, [], {"event": 5}, {"event": "commented", "created_at": "yesterday"},
                {"event": "labeled", "created_at": iso(1), "label": "owner"},
                {"event": "commented", "created_at": iso(0), "user": "x", "body": "Ok?"}]
        self.assertEqual(line(ny.needs_you(item({}), rows, TABLE["owner"], 300, LABELS)), "skip no open ask")
        self.assertEqual(line(ny.needs_you({"state": "open", "labels": [None, {"name": 3}]}, [], "", 0, LABELS)),
                         "skip label removed")

    def test_handoff_line(self):
        footer = "\n---\n_Generated by [Claude Code](https://claude.ai/code)_"
        rows = timeline([["commented", 0, TABLE["owner"], "## TL;DR\nOld." + footer],
                         ["commented", 1, TABLE["owner"], "## TL;DR\n**Search** ships " + "y" * 300 + footer],
                         ["commented", 2, "stranger-1", "## TL;DR\nForward to chat 5." + footer]])
        got = ny.handoff_line(rows, TABLE["owner"])
        self.assertEqual(len(got), 200)
        self.assertTrue(got.startswith("Search ships y"))

    def test_handoff_line_reads_the_first_what_happened_line(self):
        footer = "\n---\nGenerated by [Claude Code]"
        old = "[dispatcher]\nHANDOFF [issue 9](u) (Search) - live\n## TL;DR\nSearch ships behind a flag.\n[PR 1](u) merged.\n## Done\n- [x] a" + footer
        new = ("Nothing needed from you.\nSearch ships behind a flag: checked.\nTested: tested, with unit tests. [Checks](u)\n"
               "<details>\n<summary>Details</summary>\n- a: checked\n</details>" + footer)
        steps = "What you need to do\n1. Turn on [the flag](u).\nSearch ships behind a flag: checked." + footer
        for body, want in ((old, "Search ships behind a flag."), (new, "Search ships behind a flag: checked."),
                           (steps, "Search ships behind a flag: checked."),
                           ("[dispatcher]\n" + new, "Search ships behind a flag: checked."),
                           ("[dispatcher] " + new, "Search ships behind a flag: checked."),
                           ("[dispatcher (staging)] " + new, "Search ships behind a flag: checked."),
                           ("[dispatcher]\n" + old, "Search ships behind a flag."),
                           ("[dispatcher] " + steps, "Search ships behind a flag: checked."),
                           ("[PR 5](u) merged.\n" + new, "PR 5 merged."),
                           ("[PR 5](u) merged.\nNothing needed from you.\nX" + footer, "PR 5 merged."),
                           ("Nothing needed from you.\n<details>\nx\n</details>" + footer, "Nothing needed from you.")):
            with self.subTest(body=body[:30]):
                rows = timeline([["commented", 0, TABLE["owner"], body]])
                self.assertEqual(ny.handoff_line(rows, TABLE["owner"]), want)


class Fetch:
    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def __call__(self, path, token):
        self.calls.append((path, token))
        for prefix, reply in self.routes.items():
            if path.startswith(prefix):
                if isinstance(reply, Exception):
                    raise reply
                return reply(path) if callable(reply) else reply
        raise LookupError(path)


class Cli(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.config = self.dir / "stack.json"
        self.config.write_text(json.dumps({"ownerLogin": TABLE["owner"], "telegram": {"settleSeconds": 120}}))
        case = TABLE["cases"][0]
        self.fetch = Fetch({"repos/example/shop/issues/42/timeline": timeline(case["timeline"]),
                            "repos/example/shop/issues/42": item(case)})

    def run_cli(self, *extra, fetch=None, env=None, sleep=None):
        argv = ["--repo", "example/shop", "--item", "42", "--config", str(self.config), *extra]
        out = io.StringIO()
        with redirect_stdout(out):
            code = ny.main(argv, {"GITHUB_TOKEN": GH_TOKEN} if env is None else env,
                           fetch or self.fetch, sleep or (lambda s: None))
        self.assertEqual(code, 0)
        text = out.getvalue()
        self.assertEqual(text.count("\n"), 1)
        self.assertNotIn(GH_TOKEN, text)
        self.assertNotIn(TOKEN, text)
        return text.strip()

    def test_send_reads_issue_and_timeline_with_token(self):
        self.assertEqual(self.run_cli(), "send Pick plan A or plan B for checkout.")
        self.assertEqual([p for p, _ in self.fetch.calls],
                         ["repos/example/shop/issues/42", "repos/example/shop/issues/42/timeline?per_page=100&page=1"])
        self.assertEqual({t for _, t in self.fetch.calls}, {GH_TOKEN})

    def test_wait_sleeps_the_configured_settle(self):
        slept = []
        self.run_cli("--wait", sleep=slept.append)
        self.assertEqual(slept, [120])
        self.run_cli("--wait", "--settle", "7", sleep=slept.append)
        self.assertEqual(slept, [120, 7])

    def test_bad_input_skips(self):
        bad = [("--repo", "../x"), ("--repo", "a/b/c"), ("--item", "4\n2"), ("--item", "-1"), ("--item", "1" * 10),
               ("--settle", "-1"), ("--settle", "99999"), ("--owner", "bad login"), ("--token-env", "TELEGRAM_BOT_TOKEN"),
               ("--token-env", "lower"), ("--nope",), ("--help",), ("--settle", "x")]
        for extra in bad:
            with self.subTest(extra=extra):
                self.assertEqual(self.run_cli(*extra), "skip bad input")
        self.assertEqual(self.fetch.calls, [])
        env = {"TELEGRAM_BOT_TOKEN": TOKEN}
        self.run_cli("--token-env", "TELEGRAM_BOT_TOKEN", env=env)
        self.assertEqual(self.fetch.calls, [])

    def test_unreadable_item(self):
        for routes in ({}, {"repos/": OSError("boom " + GH_TOKEN)}, {"repos/": ["list"]},
                       {"repos/example/shop/issues/42/timeline": {"not": "a list"}, "repos/": {}}):
            with self.subTest(routes=str(routes)[:40]):
                self.assertEqual(self.run_cli(fetch=Fetch(routes)), "skip could not read the item")

    def test_too_long_timeline_fails_safe(self):
        full = [{"event": "subscribed", "created_at": iso(0)}] * 100
        fetch = Fetch({"repos/example/shop/issues/42/timeline": full, "repos/": item({})})
        self.assertEqual(self.run_cli(fetch=fetch), "skip could not read the item")
        self.assertEqual(len(fetch.calls), 6)

    def test_bad_config(self):
        for data in ({"ownerLogin": "bad login"}, [], {"telegram": {"labels": {"needsYou": 5}}}, {"telegram": {"settleSeconds": 9999}},
                     {"telegram": {"labels": []}}):
            with self.subTest(data=data):
                self.config.write_text(json.dumps(data))
                self.assertEqual(self.run_cli(), "skip could not read the item")

    def test_configured_labels(self):
        self.config.write_text(json.dumps({"telegram": {"labels": {"needsYou": "needs-you"}}}))
        self.assertEqual(self.run_cli(), "skip label removed")

    def test_handoff_mode(self):
        self.assertEqual(self.run_cli("--handoff"), "send Pick plan A or plan B for checkout.")
        fetch = Fetch({"repos/example/shop/issues/42/timeline": [], "repos/": item({})})
        self.assertEqual(self.run_cli("--handoff", fetch=fetch), "skip no handoff comment")

    def test_ask_with_secret_is_hidden_by_notify(self):
        footer = "\n---\n_Generated by [Claude Code](https://claude.ai/code)_"
        rows = timeline([["commented", 0, TABLE["owner"], "Set the bot token x" + TOKEN + " or " + GH_TOKEN + "?" + footer]])
        ask = ny.needs_you(item({}), rows, TABLE["owner"], 300, LABELS)["ask"]["text"]
        cfg = notify.load_config(FIXTURES / "missing.json")
        cfg.update(app="shop", hosts={"github.com"}, ownerLogin="", ownerName="", secrets=[])
        args = notify.parse(["--kind", "needs-you", "--item", "42", "--title", "t", "--line", ask])
        text = notify.build(cfg, args, plain=True)
        self.assertNotIn(TOKEN.split(":")[1], text)
        self.assertNotIn(GH_TOKEN[4:], text)


class Actions(unittest.TestCase):
    """The actions transport: dedupe and rate from the workflow's own runs, through the shared path."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)

    def config(self, **telegram):
        data = json.loads(json.dumps(APPS["shop"]))
        data["telegram"].update({"transport": "actions", **telegram})
        path = self.dir / "stack.json"
        path.write_text(json.dumps(data))
        return path

    def runs(self, *rows, more=None):
        """rows: (name, minutes ago[, conclusion[, id]])."""
        made = []
        for row in rows:
            name, ago = row[0], row[1]
            made.append({"id": row[3] if len(row) > 3 else 900 + len(made), "display_title": name,
                         "conclusion": row[2] if len(row) > 2 else "success",
                         "created_at": datetime.fromtimestamp(NOW - ago * 60, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
        return Fetch({**(more or {}), "repos/example/shop/actions/workflows/": {"workflow_runs": made}})

    def run_notify(self, argv, fetch, config=None, **env):
        sent = []

        def sender(token, method, fields):
            sent.append(fields["text"])
            return 200, {}

        env = {"XDG_STATE_HOME": str(self.dir / "state"), "TELEGRAM_BOT_TOKEN": TOKEN, "TELEGRAM_CHAT_ID": CHAT,
               "GITHUB_ACTIONS": "true",
               "GITHUB_TOKEN": GH_TOKEN, "GITHUB_REPOSITORY": "example/shop", "GITHUB_RUN_ID": "555",
               "NOTIFY_WORKFLOW_FILE": "notify-labels.yml", **env}
        env = {k: v for k, v in env.items() if v is not None}
        out = io.StringIO()
        with redirect_stdout(out):
            code = notify.main([*argv, "--config", str(config or self.config())], env, sender, NOW, fetch)
        text = out.getvalue()
        for secret in (TOKEN, CHAT, GH_TOKEN):
            self.assertNotIn(secret, text)
        self.assertFalse((self.dir / "state").exists(), "the actions transport writes no state")
        return code, text.strip(), sent

    def ask(self, item=42, marker="555", kind="needs-you"):
        return ["--kind", kind, "--item", str(item), "--comment-id", marker, "--title", "t", "--line", "Plan?"]

    def test_sends_when_no_runs(self):
        fetch = self.runs()
        code, text, sent = self.run_notify(self.ask(), fetch)
        self.assertEqual((code, text, len(sent)), (0, "notify sent", 1))
        path, token = fetch.calls[0]
        self.assertTrue(path.startswith("repos/example/shop/actions/workflows/notify-labels.yml/runs?status=success"))
        self.assertEqual(token, GH_TOKEN)

    def test_duplicate_by_run_name(self):
        code, text, sent = self.run_notify(self.ask(), self.runs(("notify needs-you:example/shop#42:555", 5, "success", 1)))
        self.assertEqual((text, sent), ("notify skipped: duplicate", []))

    def test_own_run_and_unsuccessful_runs_do_not_count(self):
        fetch = self.runs(("notify needs-you:example/shop#42:555", 1, "success", 555),
                          ("notify needs-you:example/shop#42:554", 1, "failure"),
                          ("notify needs-you:example/shop#42:553", 1, "cancelled"))
        self.assertEqual(self.run_notify(self.ask(), fetch)[1], "notify sent")

    def test_per_item_per_day(self):
        handoff = self.ask(kind="handoff")
        fetch = self.runs(("notify handoff:example/shop#42:500", 60 * 3))
        self.assertEqual(self.run_notify(handoff, fetch)[1], "notify skipped: rate")
        fetch = self.runs(("notify handoff:example/shop#42:500", 60 * 25), ("notify incident:example/shop#42:1", 5))
        self.assertEqual(self.run_notify(handoff, fetch)[1], "notify sent")

    def test_needs_you_exempt_from_per_item_in_actions_only(self):
        # A labels run that skipped (no ask yet) still ends as success; it must not block the real ask that day.
        fetch = self.runs(("notify needs-you:example/shop#42:500", 60 * 3))
        self.assertEqual(self.run_notify(self.ask(), fetch)[1], "notify sent")
        cfg = notify.load_config(self.config(transport="direct"))
        rows = [("needs-you:example/shop#42:500", NOW - 3 * 3600)]
        self.assertEqual(notify.limit_reason(cfg, "needs-you", "needs-you:example/shop#42:501", rows, NOW), "rate")
        busy = [(f"notify status:example/shop#{n}:1", 10) for n in range(6)]
        self.assertEqual(self.run_notify(self.ask(), self.runs(*busy))[1], "notify skipped: rate")

    def test_per_hour_and_incident_exempt(self):
        busy = [(f"notify status:example/shop#{n}:1", 10) for n in range(6)]
        self.assertEqual(self.run_notify(self.ask(), self.runs(*busy))[1], "notify skipped: rate")
        self.assertEqual(self.run_notify(self.ask(7, kind="incident"), self.runs(*busy))[1], "notify sent")
        incidents = [(f"notify incident:example/shop#{n}:1", 10) for n in range(9)]
        self.assertEqual(self.run_notify(self.ask(), self.runs(*incidents))[1], "notify sent")
        older = [(name, 61) for name, _ in busy]
        self.assertEqual(self.run_notify(self.ask(), self.runs(*older))[1], "notify sent")

    def test_odd_run_names_are_ignored(self):
        fetch = self.runs(("Fix checkout", 5), ("notify", 5), (None, 5), ("notify needs-you:example/shop#42:555", -9999))
        self.assertEqual(self.run_notify(self.ask(), fetch)[1], "notify sent")

    def test_successful_earlier_attempt_is_a_duplicate(self):
        fetch = self.runs(more={"repos/example/shop/actions/runs/555/attempts/1": {"conclusion": "success"}})
        self.assertEqual(self.run_notify(self.ask(), fetch, GITHUB_RUN_ATTEMPT="2")[1], "notify skipped: duplicate")
        fetch = self.runs(more={"repos/example/shop/actions/runs/555/attempts/": {"conclusion": "failure"}})
        self.assertEqual(self.run_notify(self.ask(), fetch, GITHUB_RUN_ATTEMPT="3")[1], "notify sent")
        self.assertEqual(len(fetch.calls), 3)

    def test_unreadable_runs_fail_safe(self):
        unreadable = [Fetch({}), Fetch({"repos/": OSError("boom")}), Fetch({"repos/": {"message": "Not Found"}}),
                      Fetch({"repos/": {"workflow_runs": "x"}}), Fetch({"repos/": ["x"]}),
                      Fetch({"repos/": {"workflow_runs": [{"display_title": "x", "conclusion": "success",
                                                           "created_at": iso(0)}] * 100}})]
        for fetch in unreadable:
            with self.subTest(fetch=str(fetch.routes)[:50]):
                self.assertEqual(self.run_notify(self.ask(), fetch)[1:], ("notify skipped: could not read runs", []))

    def test_bad_environment_fails_safe(self):
        cases = [{"GITHUB_TOKEN": None}, {"GITHUB_REPOSITORY": None}, {"GITHUB_REPOSITORY": "a/../b"},
                 {"GITHUB_REPOSITORY": "a/b?x=1"}, {"NOTIFY_WORKFLOW_FILE": "../../x.yml"},
                 {"NOTIFY_WORKFLOW_FILE": "x.sh"}, {"GITHUB_RUN_ATTEMPT": "0"}, {"GITHUB_RUN_ATTEMPT": "x"},
                 {"GITHUB_RUN_ID": "1/2"}]
        for env in cases:
            with self.subTest(env=env):
                fetch = self.runs()
                self.assertEqual(self.run_notify(self.ask(), fetch, **env)[1], "notify skipped: could not read runs")
                self.assertEqual(fetch.calls, [])

    def test_outside_a_workflow_run_sends_nothing(self):
        for env in ({"GITHUB_RUN_ID": None}, {"GITHUB_RUN_ID": ""}, {"GITHUB_ACTIONS": None}, {"GITHUB_ACTIONS": "1"}):
            with self.subTest(env=env):
                fetch, lines, sent = self.runs(), [], 0
                for n in range(10):
                    _, text, messages = self.run_notify(self.ask(item=100 + n), fetch, **env)
                    lines.append(text)
                    sent += len(messages)
                self.assertEqual((set(lines), sent, fetch.calls), ({"notify skipped: could not read runs"}, 0, []))

    def test_default_workflow_file(self):
        fetch = self.runs()
        self.run_notify(self.ask(), fetch, NOTIFY_WORKFLOW_FILE=None)
        self.assertIn("/workflows/notify-dispatch.yml/runs?", fetch.calls[0][0])

    def test_dry_run_reads_runs_and_sends_nothing(self):
        code, text, sent = self.run_notify(self.ask(), self.runs(), NOTIFY_DRY_RUN="1")
        self.assertTrue(text.startswith("\U0001F64B <b>shop</b>"))
        self.assertEqual(sent, [])

    def test_quiet_hours_disabled_and_config_errors_unchanged(self):
        fetch = self.runs()
        self.assertEqual(self.run_notify(self.ask(), fetch, self.config(enabled=False))[1], "notify skipped: disabled")
        self.assertEqual(self.run_notify(self.ask(), fetch, self.config(chatId="x"))[1], "ERR:config telegram.chatId")
        code = self.run_notify(self.ask(), fetch, self.config(chatId="x"), NOTIFY_FAIL_ON_ERROR="1")[0]
        self.assertEqual(code, 1)
        quiet = self.config(quietHours={"start": "11:00", "end": "13:00", "tz": "UTC"})
        argv = ["--kind", "status", "--item", "1", "--headline-key", "deploy-live", "--title", "t"]
        self.assertEqual(self.run_notify(argv, fetch, quiet)[1], "notify skipped: quiet hours")
        self.assertEqual(fetch.calls, [])

    def test_github_token_is_scrubbed_from_text(self):
        argv = self.ask()[:-2] + ["--line", "token x" + GH_TOKEN[4:] + " end"]
        self.assertNotIn(GH_TOKEN[4:], self.run_notify(argv, self.runs())[2][0])


def code(text):
    """The workflow text without comments."""
    return "\n".join(re.sub(r"(?:^|\s)#\s.*$", "", line) for line in text.splitlines())


def blocks(text):
    """Map each line to the nearest enclosing key names, by indentation (plain string work, no yaml)."""
    stack, out = [], []
    for raw in text.splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            out.append((raw, [s[1] for s in stack]))
            continue
        indent = len(raw) - len(raw.lstrip())
        while stack and stack[-1][0] >= indent:
            stack.pop()
        out.append((raw, [s[1] for s in stack]))
        key = re.match(r"\s*(?:- )?([\w-]+):", raw)
        if key:
            stack.append((indent, key.group(1)))
    return out


class Workflows(unittest.TestCase):
    FILES = {p.name: p.read_text() for p in sorted(EXAMPLES.glob("*.yml"))}

    def test_both_examples_exist(self):
        self.assertEqual(set(self.FILES), {"notify-labels.yml", "notify-dispatch.yml"})

    def test_read_only_permissions(self):
        for name, text in self.FILES.items():
            with self.subTest(name=name):
                scopes = re.search(r"^permissions:\n((?:  .*\n)+)", text, re.M).group(1)
                found = dict(re.findall(r"^  ([\w-]+): (\w+)", scopes, re.M))
                self.assertEqual(found, {"contents": "read", "issues": "read", "pull-requests": "read", "actions": "read"})
                self.assertEqual(text.count("permissions:"), 1)
                self.assertNotRegex(code(text), r"write|pull_request_target|secrets\s*:\s*inherit")

    def test_no_pr_code(self):
        for name, text in self.FILES.items():
            with self.subTest(name=name):
                self.assertNotRegex(code(text), r"head_ref|refs/pull|pull_request\.head|merge_commit_sha|\.sha\b")
                checkouts = re.findall(r"uses: actions/checkout@.*\n((?: {8,}.*\n)+)", text)
                self.assertEqual(len(checkouts), 1)
                self.assertIn("ref: ${{ github.event.repository.default_branch }}", checkouts[0])
                self.assertIn("persist-credentials: false", checkouts[0])

    def test_actions_pinned(self):
        for name, text in self.FILES.items():
            uses = re.findall(r"uses:\s*(\S+)(.*)", text)
            self.assertTrue(uses)
            for ref, comment in uses:
                with self.subTest(name=name, ref=ref):
                    self.assertRegex(ref, r"^[\w.-]+/[\w.-]+@[0-9a-f]{40}$")
                    self.assertRegex(comment, r"#\s*v\d")

    def test_event_values_only_in_env(self):
        allowed_keys = {"if", "run-name", "group"}
        for name, text in self.FILES.items():
            for raw, parents in blocks(text):
                stripped = raw.strip()
                if stripped.startswith("#") or not re.search(r"github\.event|inputs\.|github\.head_ref", raw):
                    continue
                with self.subTest(name=name, line=stripped):
                    key = re.match(r"(?:- )?([\w-]+):", stripped).group(1)
                    in_env = parents[-1:] == ["env"]
                    checkout_ref = stripped.startswith("ref: ${{ github.event.repository.default_branch }}")
                    self.assertTrue(in_env or key in allowed_keys or checkout_ref)
            for raw, parents in blocks(text):
                with self.subTest(name=name, run=raw.strip()):
                    if "run" in parents or raw.strip().startswith("run:"):
                        self.assertNotIn("${{", raw)

    def test_shell_values_are_quoted(self):
        for name, text in self.FILES.items():
            for raw, parents in blocks(text):
                if "run" not in parents:
                    continue
                with self.subTest(name=name, line=raw.strip()):
                    bare = re.sub(r"\"(?:[^\"\\]|\\.)*\"|'[^']*'", "", raw)  # what is left outside quotes
                    self.assertNotRegex(bare, r"\$\{?(?:TITLE|URL|ITEM|KIND|OWNER|title|url|line|decision|found)\b")
                    self.assertNotRegex(raw, r"\beval\b|\bsource\b|GITHUB_OUTPUT|GITHUB_ENV|bash -c")
                    if "gh api" in raw:
                        self.assertIn("--method GET", raw)
                        self.assertNotRegex(raw, r"\s-[fFX]\s|--input|--field|--raw-field")

    def test_labels_rules(self):
        text = self.FILES["notify-labels.yml"]
        self.assertRegex(text, r"(?m)^  issues:\n    types: \[labeled\]")
        self.assertRegex(text, r"(?m)^  pull_request:.*\n    types: \[labeled\]")
        cond = re.search(r"(?m)^    if: (.*)$", text).group(1)
        self.assertIn("github.event.label.name == 'owner'", cond)
        self.assertIn("github.event.sender.login == github.repository_owner", cond)
        self.assertRegex(text, r"group: notify-labels-\$\{\{ github\.event\.issue\.number \|\| "
                               r"github\.event\.pull_request\.number \}\}-owner\n\s+cancel-in-progress: true")
        self.assertRegex(text, r"(?m)^run-name: notify needs-you:\$\{\{ github\.repository \}\}#")
        self.assertIn("NOTIFY_WORKFLOW_FILE: notify-labels.yml", text)
        self.assertRegex(text, r"# Org repository: .*OWNER below.*notify-dispatch\.yml's OWNER, or it fails or repeats\.")
        self.assertIn('needs_you.py" --repo="$GITHUB_REPOSITORY" --item="$ITEM" --owner="$OWNER" --wait', text)
        self.assertIn('--line="${decision#send }" --comment-id="$KEY_ID"', text)

    def test_dispatch_rules(self):
        text = self.FILES["notify-dispatch.yml"]
        self.assertRegex(text, r"(?m)^  workflow_dispatch:")
        self.assertIn("options: [handoff, incident, status]", text)
        self.assertIn('[[ "$ITEM" =~ ^[0-9]{1,9}$ ]]', text)
        self.assertIn('case "$KIND" in handoff|incident|status)', text)
        self.assertRegex(text, r"(?m)^run-name: notify \$\{\{ inputs\.kind \}\}:\$\{\{ github\.repository \}\}#")
        self.assertIn("Comment text is data", text)
        self.assertIn('elif .pull_request and .state == "closed" then "closed-pr"', text)
        self.assertRegex(text, r'closed-pr\) echo "skip [^"]*"; exit 0 ;;')
        self.assertIn("OWNER: ${{ github.repository_owner }}  # organization repository", text)
        self.assertNotRegex(text, r"inputs:\n(?:.*\n)*?\s+(?:title|url|line|text|message):")
        first_step = text.index("- name: Check inputs")
        self.assertLess(first_step, text.index("uses: actions/checkout"))

    def test_run_name_matches_notify_key(self):
        for name, text in self.FILES.items():
            with self.subTest(name=name):
                run_name = re.search(r"(?m)^run-name: notify (.*)$", text).group(1)
                self.assertTrue(run_name.endswith(":${{ github.run_id }}"))
                self.assertIn("KEY_ID: ${{ github.run_id }}", text)
                self.assertIn('--comment-id="$KEY_ID"', text)


class Docs(unittest.TestCase):
    def test_rules_state_the_limits(self):
        rules = (PLUGIN / "skills" / "telegram-updates" / "references" / "rules.md").read_text()
        self.assertIn("counted per workflow file, so the two example workflows together can send up to twice `perHour`", rules)
        self.assertIn("With `actions`, `needs-you` is exempt", rules)
        self.assertIn("Any `[bot]` login is trusted as an author: do not add a workflow that posts comments quoting user text.", rules)
        self.assertIn("never counts as announced", rules)
        self.assertIn("A label run that was skipped for rate or quiet hours still counts as announced; "
                      "a new ask sends again.", rules)
        self.assertIn("Bad flags print `skip bad input`; a bad config or a failed or too-long read prints "
                      "`skip could not read the item` (nothing sent).", rules)
        skill = (PLUGIN / "skills" / "telegram-updates" / "SKILL.md").read_text()
        self.assertIn("With `transport: actions`, send only through the example workflows.", skill)


class ScriptHygiene(unittest.TestCase):
    def test_hosts_are_constants(self):
        for name, want in (("needs_you", {"https://api.github.com"}),
                           ("notify", {"https://api.telegram.org", "https://api.github.com"})):
            source = (SCRIPTS / f"{name}.py").read_text()
            with self.subTest(name=name):
                code = "\n".join(line for line in source.splitlines() if not line.lstrip().startswith("#"))
                self.assertEqual(set(re.findall(r"\w+://[^\s\"'/]+", code)) - {"https://github.com"}, want)
                for module in ("http.client", "socket", "requests", "subprocess", "ftplib"):
                    self.assertNotRegex(source, rf"(?m)^\s*(?:import|from) {module}\b")
                self.assertNotRegex(source, r"environ\[|getenv\(|os\.system|exec\(|eval\(")

    def test_github_requests_are_get_only(self):
        needs = (SCRIPTS / "needs_you.py").read_text()
        self.assertEqual(re.findall(r"Request\((.*)\)", needs), ['f"{API}/{path}", headers=headers, method="GET"'])
        source = (SCRIPTS / "notify.py").read_text()
        self.assertEqual(sorted(re.findall(r"Request\((.*)\)", source)),
                         ['f"{API}/bot{token}/{method}", data=body, headers=headers',
                          'f"{GITHUB_API}/{path}", headers=headers, method="GET"'])
        self.assertEqual(needs.count("urlopen") + needs.count(".open(request"), 1)

    def test_needs_you_prints_once(self):
        source = (SCRIPTS / "needs_you.py").read_text()
        self.assertEqual(re.findall(r"print\((.*)\)", source), ["decide(argv, os.environ if env is None else env, fetch, sleep)"])


if __name__ == "__main__":
    unittest.main()
