"""Offline checks for telegram-updates notify.py. No network, no real secret."""

from contextlib import redirect_stdout
from datetime import datetime, timezone
import importlib.util
import io
import json
from pathlib import Path
import re
import shutil
import tempfile
import threading
import time
import unittest

PLUGIN = Path(__file__).resolve().parents[1] / "plugins" / "telegram-updates"
SCRIPT = PLUGIN / "skills" / "telegram-updates" / "scripts" / "notify.py"
FIXTURES = PLUGIN / "fixtures"
spec = importlib.util.spec_from_file_location("notify", SCRIPT)
notify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(notify)

# Fake secrets, built at runtime so no secret-shaped literal sits in the repository.
TOKEN = "1234567" + "89:" + "AAF" + "x" * 32
CHAT = "-100" + "9876543210"
NOW = 1768478400  # 2026-01-15 12:00 UTC, matches fixtures/sent.jsonl
APPS = json.loads((FIXTURES / "apps.json").read_text())
CASES = json.loads((FIXTURES / "cases.json").read_text())
GOLDEN = json.loads((FIXTURES / "golden.json").read_text())


class Stub:
    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []

    def __call__(self, token, method, fields):
        self.calls.append((method, dict(fields)))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.state = self.dir / "telegram-updates" / "sent.jsonl"

    def config(self, app="shop", **telegram):
        data = json.loads(json.dumps(APPS[app]))
        data["telegram"].update(telegram)
        path = self.dir / "stack.json"
        path.write_text(json.dumps(data))
        return path

    def run_notify(self, argv, sender=None, now=NOW, secrets=True, config=None, **env):
        env = {"XDG_STATE_HOME": str(self.dir), **env}
        if secrets:
            env.update(TELEGRAM_BOT_TOKEN=TOKEN, TELEGRAM_CHAT_ID=CHAT)
        out = io.StringIO()
        with redirect_stdout(out):
            code = notify.main([*argv, "--config", str(config or self.config())], env,
                               sender or Stub((200, {"ok": True})), now)
        text = out.getvalue()
        self.assertNotIn(TOKEN, text)
        self.assertNotIn(CHAT, text)
        return code, text.strip()


class Golden(Base):
    def test_each_kind_for_two_apps(self):
        for app in APPS:
            cfg = notify.load_config(self.config(app))
            for kind, argv in CASES.items():
                with self.subTest(app=app, kind=kind):
                    args = notify.parse(argv)
                    want = GOLDEN[f"{app}/{kind}"]
                    self.assertEqual(notify.build(cfg, args), want["html"])
                    self.assertEqual(notify.build(cfg, args, plain=True), want["plain"])
                    self.assertLessEqual(len(want["html"].splitlines()), 5)

    def test_title_is_cut_to_120(self):
        cfg = notify.load_config(self.config())
        args = notify.parse(CASES["incident"][:-4] + ["--title", "x" * 300])  # incident shows the title as its headline
        header = notify.build(cfg, args, plain=True).splitlines()[0]
        self.assertEqual(header.count("x"), 119)  # cut to 120 with the ellipsis; link() then shows it as three dots

    def test_needs_you_is_what_to_do_and_one_link(self):
        cfg = notify.load_config(self.config())
        args = notify.parse(CASES["needs-you"] + ["--link", "https://shop.example.net/status"])
        text = notify.build(cfg, args, plain=True)
        self.assertEqual(text.count("https://"), 1)
        self.assertEqual(len(text.splitlines()), 2)
        self.assertNotIn("Checkout", text)

    def test_deploy_gate_and_fallback_to_status(self):
        live = notify.parse(["--kind", "status", "--item", "1", "--headline-key", "deploy-live", "--title", "t"])
        merged = notify.parse(["--kind", "status", "--item", "1", "--headline-key", "pr-merged", "--title", "t"])
        self.assertEqual(notify.gate(live), "deploy")
        self.assertEqual(notify.gate(merged), "status")
        self.assertFalse(notify.load_config(self.config(kinds={"status": False}))["kinds"]["deploy"])
        self.assertTrue(notify.load_config(self.config(kinds={"status": True}))["kinds"]["deploy"])
        self.assertFalse(notify.load_config(self.config(kinds={"status": True, "deploy": False}))["kinds"]["deploy"])

    def test_hygiene_of_goldens(self):
        shaped = re.compile(r"\d{6,}:[\w-]{20,}|-?\d{9,}|session_\w+|[\w.+-]+@[\w-]+\.\w+|@\w|/home/")
        for name, message in GOLDEN.items():
            for text in message.values():
                with self.subTest(name=name):
                    self.assertNotIn("example-owner", text)
                    self.assertIsNone(shaped.search(text))


class Send(Base):
    ARGV = CASES["needs-you"]

    def test_success_writes_state(self):
        stub = Stub((200, {"ok": True}))
        self.assertEqual(self.run_notify(self.ARGV, stub), (0, "notify sent"))
        method, fields = stub.calls[0]
        self.assertEqual((method, fields["parse_mode"]), ("sendMessage", "HTML"))
        self.assertIn("needs-you:example/shop#42:5001", self.state.read_text())

    def test_parse_error_retries_plain(self):
        stub = Stub((400, {"description": "Bad Request: can't parse entities"}), (200, {}))
        self.assertEqual(self.run_notify(self.ARGV, stub), (0, "notify sent"))
        self.assertEqual(len(stub.calls), 2)
        self.assertNotIn("parse_mode", stub.calls[1][1])
        self.assertEqual(stub.calls[1][1]["text"], GOLDEN["shop/needs-you"]["plain"])

    def test_other_400_does_not_retry(self):
        stub = Stub((400, {"description": "Bad Request: chat not found"}))
        self.assertEqual(self.run_notify(self.ARGV, stub), (0, "notify failed: HTTP 400"))
        self.assertEqual(len(stub.calls), 1)
        self.assertFalse(self.state.exists())

    def test_timeout_prints_class_only(self):
        stub = Stub(TimeoutError("request to " + TOKEN))
        self.assertEqual(self.run_notify(self.ARGV, stub), (0, "notify failed: TimeoutError"))

    def test_fail_on_error(self):
        code, _ = self.run_notify(self.ARGV, Stub((500, {})), NOTIFY_FAIL_ON_ERROR="1")
        self.assertEqual(code, 1)

    def test_no_secrets_skips(self):
        stub = Stub()
        self.assertEqual(self.run_notify(self.ARGV, stub, secrets=False), (0, "notify skipped: no Telegram secrets"))
        self.assertEqual(stub.calls, [])

    def test_dry_run_never_sends_or_writes(self):
        stub = Stub()
        code, text = self.run_notify(self.ARGV, stub, NOTIFY_DRY_RUN="1")
        self.assertEqual((code, text), (0, GOLDEN["shop/needs-you"]["html"]))
        self.assertEqual(stub.calls, [])
        self.assertFalse(self.state.exists())

    def test_disabled(self):
        self.assertEqual(self.run_notify(self.ARGV, config=self.config(enabled=False)),
                         (0, "notify skipped: disabled"))
        off = self.config(kinds={"needs-you": False})
        self.assertEqual(self.run_notify(self.ARGV, config=off), (0, "notify skipped: disabled"))


class Limits(Base):
    def setUp(self):
        super().setUp()
        self.state.parent.mkdir(parents=True)
        shutil.copy(FIXTURES / "sent.jsonl", self.state)

    def argv(self, kind, item, marker):
        extra = ["--headline-key", "deploy-live"] if kind == "status" else []
        return ["--kind", kind, "--item", str(item), "--comment-id", marker, "--title", "t", *extra]

    def test_duplicate(self):
        self.assertEqual(self.run_notify(CASES["needs-you"]), (0, "notify skipped: duplicate"))

    def test_per_hour(self):
        self.assertEqual(self.run_notify(self.argv("status", 80, "1")), (0, "notify skipped: rate"))

    def test_incident_exempt_from_per_hour_only(self):
        self.assertEqual(self.run_notify(self.argv("incident", 71, "1")), (0, "notify sent"))
        self.assertEqual(self.run_notify(self.argv("incident", 70, "2")), (0, "notify skipped: rate"))
        self.assertEqual(self.run_notify(self.argv("incident", 72, "3")), (0, "notify sent"))

    def test_actions_transport_outside_actions_sends_nothing(self):
        stub, before = Stub(), self.state.read_text()
        self.assertEqual(self.run_notify(CASES["status"], stub, config=self.config(transport="actions")),
                         (0, "notify skipped: could not read runs"))
        self.assertEqual((stub.calls, self.state.read_text()), ([], before))

    def test_relative_state_home_is_ignored(self):
        self.assertEqual(notify.state_path({"XDG_STATE_HOME": "rel"}),
                         Path.home() / ".local" / "state" / "telegram-updates" / "sent.jsonl")

    def test_state_write_error_after_send_still_says_sent(self):
        original = notify.write_state

        def broken(path, rows):
            raise PermissionError("read-only")

        notify.write_state = broken
        self.addCleanup(setattr, notify, "write_state", original)
        self.assertEqual(self.run_notify(self.argv("incident", 93, "1"), NOTIFY_FAIL_ON_ERROR="1"), (0, "notify sent"))

    def test_state_write_cleans_temp_file(self):
        rows = [("k", float("inf"))]  # int(inf) fails inside write_state
        self.assertRaises(OverflowError, notify.write_state, self.state, rows)
        self.assertEqual(sorted(p.name for p in self.state.parent.iterdir()), ["sent.jsonl"])

    def test_incidents_do_not_fill_per_hour(self):
        rows = [{"key": f"incident:example/shop#{i}:a", "time": NOW - 60} for i in range(10)]
        self.state.write_text("".join(json.dumps(r) + "\n" for r in rows))
        self.assertEqual(self.run_notify(self.argv("status", 94, "1")), (0, "notify sent"))

    def test_bad_flags(self):
        self.assertEqual(self.run_notify(["--kind", "foo", "--item", "1"]), (0, "ERR:input args"))
        self.assertEqual(self.run_notify(["--kind", "status"], NOTIFY_FAIL_ON_ERROR="1"), (1, "ERR:input args"))

    def test_state_home_is_a_file(self):
        home = self.dir / "file"
        home.write_text("x")
        for extra in ({}, {"NOTIFY_FAIL_ON_ERROR": "1"}):
            with self.subTest(extra=extra):
                code, text = self.run_notify(self.argv("incident", 91, "1"), XDG_STATE_HOME=str(home), **extra)
                self.assertEqual((code, text), (len(extra), "notify failed: NotADirectoryError"))

    def test_no_nofollow_flag(self):
        import os
        saved = os.O_NOFOLLOW
        del os.O_NOFOLLOW
        self.addCleanup(setattr, os, "O_NOFOLLOW", saved)
        self.assertEqual(self.run_notify(self.argv("incident", 86, "1")), (0, "notify failed: AttributeError"))

    def test_symlinked_lock_is_not_followed(self):
        target = self.dir / "target"
        (self.state.parent / "sent.lock").symlink_to(target)
        self.assertEqual(self.run_notify(self.argv("incident", 92, "1")), (0, "notify failed: OSError"))
        self.assertFalse(target.exists())

    def test_binary_state_file(self):
        self.state.write_bytes(b"\xff\xfe not utf-8\n")
        self.assertEqual(self.run_notify(self.argv("incident", 96, "1")), (0, "notify sent"))
        self.assertEqual(self.run_notify(self.argv("incident", 97, "1"), NOTIFY_DRY_RUN="1")[0], 0)

    def test_infinite_and_future_rows_are_ignored(self):
        rows = [{"key": "status:example/shop#1:a", "time": "Infinity"}]
        rows += [{"key": f"status:example/shop#{i}:a", "time": NOW + 10 ** 6} for i in range(2, 9)]
        text = "".join(json.dumps(r) + "\n" for r in rows).replace('"Infinity"', "Infinity") + '{"key": "k", "time": 1e400}\n'
        self.state.write_text(text)
        self.assertEqual(self.run_notify(self.argv("status", 98, "1")), (0, "notify sent"))
        kept = self.state.read_text()
        self.assertNotIn("Infinity", kept)
        self.assertNotIn("#2:", kept)

    def test_non_json_200_counts_as_sent(self):
        self.assertEqual(notify.as_json(b"<html>"), {})
        self.assertEqual(self.run_notify(self.argv("incident", 99, "1"), Stub((200, {}))), (0, "notify sent"))
        self.assertEqual(self.run_notify(self.argv("incident", 99, "1")), (0, "notify skipped: duplicate"))

    def test_bad_state_line_does_not_hide_later_lines(self):
        self.state.write_text("not json\n" + self.state.read_text())
        self.assertEqual(self.run_notify(CASES["needs-you"]), (0, "notify skipped: duplicate"))

    def test_state_written_private(self):
        self.assertEqual(self.run_notify(self.argv("incident", 71, "1")), (0, "notify sent"))
        self.assertEqual(self.state.stat().st_mode & 0o777, 0o600)
        self.assertEqual(sorted(p.name for p in self.state.parent.iterdir()), ["sent.jsonl", "sent.lock"])

    def test_overlapping_runs_send_once(self):
        argv = [*self.argv("incident", 90, "1"), "--config", str(self.config())]
        env = {"XDG_STATE_HOME": str(self.dir), "TELEGRAM_BOT_TOKEN": TOKEN, "TELEGRAM_CHAT_ID": CHAT}
        calls = []

        def slow(token, method, fields):
            calls.append(method)
            time.sleep(0.2)
            return 200, {}

        out = io.StringIO()
        with redirect_stdout(out):
            runs = [threading.Thread(target=notify.main, args=(argv, env, slow, NOW)) for _ in range(2)]
            for run in runs:
                run.start()
            for run in runs:
                run.join()
        self.assertEqual(len(calls), 1)
        self.assertEqual(sorted(out.getvalue().split("\n")[:2]), ["notify sent", "notify skipped: duplicate"])


class Quiet(Base):
    def at(self, hour, minute=0):
        # Europe/Berlin is UTC+1 in January.
        return datetime(2026, 1, 15, hour - 1, minute, tzinfo=timezone.utc).timestamp()

    def quiet_config(self):
        return self.config("notes")

    def test_across_midnight(self):
        cfg = notify.load_config(self.quiet_config())
        self.assertEqual(notify.quiet_mode(cfg, "status", self.at(23, 30)), "skip")
        self.assertEqual(notify.quiet_mode(cfg, "status", self.at(6, 59)), "skip")
        self.assertEqual(notify.quiet_mode(cfg, "status", self.at(7)), "loud")
        self.assertEqual(notify.quiet_mode(cfg, "status", self.at(21, 59)), "loud")

    def test_single_digit_hour_is_an_error(self):
        for end in ("7:00", "0\u0667:00"):
            with self.subTest(end=end):
                path = self.config("notes", quietHours={"start": "22:00", "end": end, "tz": "Europe/Berlin"})
                self.assertEqual(self.run_notify(CASES["status"], config=path), (0, "ERR:config telegram.quietHours"))

    def test_loud_silent_skip(self):
        now = self.at(23)
        stub = Stub((200, {}), (200, {}))
        self.assertEqual(self.run_notify(CASES["incident"], stub, now, config=self.quiet_config()), (0, "notify sent"))
        self.assertEqual(self.run_notify(CASES["needs-you"], stub, now, config=self.quiet_config()), (0, "notify sent"))
        self.assertEqual([c[1]["disable_notification"] for c in stub.calls], ["false", "true"])
        self.assertEqual(self.run_notify(CASES["status"], stub, now, config=self.quiet_config()),
                         (0, "notify skipped: quiet hours"))


class Config(Base):
    def write(self, data):
        path = self.dir / "bad.json"
        path.write_text(json.dumps(data))
        return path

    def test_deep_nesting(self):
        deep = "[" * 100000 + "]" * 100000
        path = self.dir / "deep.json"
        path.write_text('{"telegram": {"labels": {"x": ' + deep + "}}}")
        code, text = self.run_notify(CASES["status"], config=path)  # the JSON parser or the key walk may stop it
        self.assertEqual((code, text[:10]), (0, "ERR:config"))
        path.write_text('{"telegram": {"labels": ' + '{"x": ' * 5000 + "{}" + "}" * 5000 + "}}")
        self.assertEqual(self.run_notify(CASES["status"], config=path)[1][:10], "ERR:config")

    def test_unknown_key(self):
        path = self.write({"telegram": {"enabled": True, "chatId": "x"}})
        self.assertEqual(self.run_notify(CASES["status"], config=path), (0, "ERR:config telegram.chatId"))

    def test_allow_key_at_any_depth(self):
        path = self.write({"telegram": {"rate": {"allowBurst": 9}}})
        self.assertEqual(self.run_notify(CASES["status"], config=path), (0, "ERR:config telegram.rate.allowBurst"))
        path = self.write({"telegram": {"labels": {"x": [{"allowAll": True}]}}})
        self.assertEqual(self.run_notify(CASES["status"], config=path), (0, "ERR:config telegram.labels.x.allowAll"))
        path = self.write({"allowHosts": ["x"], "telegram": {}})
        self.assertEqual(self.run_notify(CASES["status"], config=path), (0, "ERR:config allowHosts"))

    def test_other_sections_are_ignored(self):
        path = self.write({"repo": "example/shop", "board": {"anything": 1}, "telegram": {"enabled": False}})
        self.assertEqual(self.run_notify(CASES["status"], config=path), (0, "notify skipped: disabled"))

    def test_fail_on_error_exits_one(self):
        path = self.write({"telegram": {"chatId": "x"}})
        self.assertEqual(self.run_notify(CASES["status"], config=path, NOTIFY_FAIL_ON_ERROR="1"),
                         (1, "ERR:config telegram.chatId"))

    def test_wrong_types(self):
        bad = {"rate": {"perHour": "6"}, "appName": 5, "kinds": {"needs-you": "no"}, "enabled": 1,
               "settleSeconds": True, "quietMode": {"status": 1}, "labels": [], "quietHours": "22-07"}
        for key, value in bad.items():
            with self.subTest(key=key):
                path = self.write({"telegram": {key: value}})
                self.assertEqual(self.run_notify(CASES["status"], config=path), (0, f"ERR:config telegram.{key}"))

    def test_env_names_must_be_telegram(self):
        for key in ("tokenEnv", "chatEnv"):
            path = self.write({"telegram": {key: "GITHUB_TOKEN"}})
            self.assertEqual(self.run_notify(CASES["status"], config=path), (0, f"ERR:config telegram.{key}"))

    def test_http_site_url_is_an_error(self):
        path = self.write({"telegram": {"siteUrl": "http://shop.example.net"}})
        self.assertEqual(self.run_notify(CASES["status"], config=path), (0, "ERR:config telegram.siteUrl"))


class Links(Base):
    def test_unsafe_urls_become_plain_text(self):
        cfg = notify.load_config(self.config())
        bad = ["https://evil.example.com\\@github.com/x", "https://evil.example.com@github.com/x",
               "https://github.com/x\nline", "https://github.com:8443/x", "https://github.com/x?t=" + TOKEN,
               "https://github.com/x\u200b", "http://github.com/x", "https://github.com/x?api_key=abc123",
               "https://github.com/x?access_token=abc", "https://github.com/x#sig=abc",
               "https://github.com/x?a%3D1%26api%5Fkey%3Dabc", "https://github.com/" + "x" * 500,
               "https://github.com/o/r?a=x" + TOKEN, "https://github.com/o/r?a=9999" + TOKEN,
               "https://github.com/o/r?x=1&chat_id=" + CHAT]
        for url in bad:
            with self.subTest(url=url):
                args = notify.parse(CASES["status"][:-2] + ["--url", url, "--link", url])
                for plain in (False, True):
                    text = notify.build(cfg, args, plain)
                    self.assertNotIn("href", text)
                    self.assertNotIn("evil", text)
                    self.assertNotIn(TOKEN, text)
                    self.assertEqual(len(text.splitlines()), 3)
        self.assertEqual(notify.https_host("https://github.com/example/app/pull/1#issuecomment-7640204345"),
                         "github.com")

    def test_owner_name_is_scrubbed(self):
        cfg = notify.load_config(self.config())
        args = notify.parse(CASES["status"][:-2] + ["--title", "Owner asked for this"])
        self.assertNotIn("Owner", notify.build(cfg, args, plain=True))

    def test_zero_width_cannot_split_a_secret(self):
        cfg = notify.load_config(self.config())
        glued = TOKEN.split(":")[1]
        for title in (TOKEN[:5] + chr(0x200B) + TOKEN[5:], "x" + TOKEN, chr(0x0667) + TOKEN, "9999" + TOKEN,
                      TOKEN[:5] + chr(0xAD) + TOKEN[5:], TOKEN[:5] + chr(0x061C) + TOKEN[5:]):
            with self.subTest(title=title):
                args = notify.parse(CASES["status"][:-2] + ["--title", title])
                text = notify.build(cfg, args, plain=True)
                self.assertIn("[hidden]", text)
                self.assertNotIn(glued, text)

    def test_fullwidth_at_is_scrubbed(self):
        cfg = notify.load_config(self.config())
        args = notify.parse(CASES["status"][:-2] + ["--title", "ask jane" + chr(0xFF20) + "example.com"])
        self.assertIn("[email]", notify.build(cfg, args, plain=True))

    def test_configured_secret_values_are_hidden(self):
        short_chat = "12345678"
        env = {"TELEGRAM_BOT_TOKEN": TOKEN, "TELEGRAM_CHAT_ID": short_chat}
        stub = Stub((200, {}))
        half = TOKEN.split(":")[1]
        argv = ["--kind", "incident", "--item", "88", "--title", "half " + half + " chat " + short_chat,
                "--url", "https://github.com/o/r?x=" + half]
        self.assertEqual(self.run_notify(argv, stub, secrets=False, **env), (0, "notify sent"))
        text = stub.calls[0][1]["text"]
        self.assertNotIn(half, text)
        self.assertNotIn(short_chat, text)
        self.assertNotIn("href", text)

    def test_url_with_lone_surrogate_is_plain_text(self):
        self.assertIsNone(notify.https_host("https://github.com/x" + chr(0xD800)))
        stub = Stub((200, {}))
        argv = ["--kind", "incident", "--item", "87", "--title", "t", "--url", "https://github.com/x" + chr(0xD800)]
        self.assertEqual(self.run_notify(argv, stub), (0, "notify sent"))

    def test_lone_surrogate_is_dropped(self):
        stub = Stub((200, {}))
        argv = ["--kind", "incident", "--item", "95", "--title", "broken " + chr(0xD800) + "text"]
        self.assertEqual(self.run_notify(argv, stub), (0, "notify sent"))
        self.assertIn("broken text", stub.calls[0][1]["text"])


class Headlines(Base):
    def test_key_must_match_kind(self):
        cfg = notify.load_config(self.config(headlines={"issue": "free text", "cart-live": "Cart is live"}))
        cases = [("needs-you", "deploy-live", None), ("needs-you", "cart-live", None),
                 ("status", "issue", None), ("status", "pr", None),
                 ("needs-you", "issue", "An issue needs you"), ("status", "cart-live", "Cart is live")]
        for kind, key, want in cases:
            with self.subTest(kind=kind, key=key):
                args = notify.parse(["--kind", kind, "--item", "1", "--headline-key", key, "--title", "t"])
                if want is None:
                    self.assertRaises(ValueError, notify.build, cfg, args)
                else:
                    self.assertIn(want, notify.build(cfg, args, plain=True))


class ScriptHygiene(unittest.TestCase):
    source = SCRIPT.read_text()

    def test_one_api_host(self):
        urls = set(re.findall(r"\w+://[^\s\"'/]+", self.source))
        self.assertEqual(urls, {"https://api.telegram.org", "https://api.github.com"})
        hosts = set(re.findall(r"\b(?:[a-z0-9-]+\.)+(?:com|org|net|io|dev|app|me)\b", self.source))
        self.assertEqual(hosts, {"api.telegram.org", "api.github.com", "github.com"})  # github.com: links only

    def test_requests_only_to_api(self):
        self.assertEqual(self.source.count("urllib.request.Request("), 2)
        self.assertIn('Request(f"{API}/bot{token}/{method}"', self.source)
        self.assertIn('Request(f"{GITHUB_API}/{path}", headers=headers, method="GET")', self.source)
        self.assertEqual(len(re.findall(r"(?<!os)\.open\(|urlopen\(", self.source)), 2)
        for module in ("http.client", "socket", "requests", "subprocess"):
            self.assertNotRegex(self.source, rf"^\s*(?:import|from) {module}\b", module)
        self.assertNotRegex(self.source, r"environ\[|getenv\(")

    def test_never_prints_secret_values(self):
        for line in re.findall(r"print\((.*)\)", self.source):
            self.assertNotRegex(line, r"\btoken\b|\bchat\b|env\.get")


if __name__ == "__main__":
    unittest.main()
