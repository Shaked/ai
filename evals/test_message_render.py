"""Offline checks for message.py, channels/telegram.py and the --message path of notify.py. No network, no real secret."""

from contextlib import redirect_stdout
from datetime import datetime, timezone
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.error

PLUGIN = Path(__file__).resolve().parents[1] / "plugins" / "owner-updates"
SKILL = PLUGIN / "skills" / "owner-updates"
SCRIPTS = SKILL / "scripts"
FIXTURES = PLUGIN / "fixtures" / "messages"
spec = importlib.util.spec_from_file_location("notify", SCRIPTS / "notify.py")
notify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(notify)
msg = sys.modules["message"]
telegram = sys.modules["channels.telegram"]

TOKEN = "1234567" + "89:" + "AAF" + "x" * 32  # fake, built at runtime
CHAT = "-100" + "9876543210"
NOW = 1768478400  # 2026-01-15 12:00 UTC
PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360000002000001e221bc330000000049454e44ae426082")
NAMES = sorted(p.stem for p in FIXTURES.glob("*.json"))
DATA = {n: json.loads((FIXTURES / f"{n}.json").read_text()) for n in NAMES}


def visible(text):
    return telegram.visible(text)


class Stub:
    """A post(token, method, fields, photo=None) that answers from a list and records every call."""

    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []

    def __call__(self, token, method, fields, photo=None):
        self.calls.append((method, dict(fields), photo))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)
        (self.dir / "docs").mkdir()
        (self.dir / "docs" / "share-dialog.png").write_bytes(PNG)
        self.stack = self.dir / "stack.json"
        self.write_config()

    def write_config(self, **telegram_keys):
        keys = {"enabled": True, "transport": "direct", "siteUrl": "https://example.com", "appName": "Example App",
                "kinds": {"deploy": True, "preview": True, "alert": True, "needs-you": True, "incident": True,
                          "handoff": True, "status": True}}
        keys.update(telegram_keys)
        data = {"repo": "example/shop", "ownerLogin": "example-owner", "ownerName": "Owner", "telegram": keys}
        self.stack.write_text(json.dumps(data))
        return self.stack

    def cfg(self, **telegram_keys):
        cfg = notify.load_config(self.write_config(**telegram_keys))
        cfg["root"] = self.dir
        return cfg

    def message_file(self, name, edit=None, folder=None):
        data = json.loads(json.dumps(DATA[name]["message"]))
        if edit:
            edit(data)
        handle, found = tempfile.mkstemp(dir=folder or self.dir, prefix=name + "-", suffix=".json")
        with os.fdopen(handle, "w") as out:
            json.dump(data, out)
        return Path(found)

    def run_notify(self, argv, sender=None, now=NOW, secrets=True, **env):
        env = {"XDG_STATE_HOME": str(self.dir / "state"), "NOTIFY_DRY_RUN": "1", **env}
        if secrets:
            env.update(TELEGRAM_BOT_TOKEN=TOKEN, TELEGRAM_CHAT_ID=CHAT)
        out = io.StringIO()
        cwd = os.getcwd()
        os.chdir(self.dir)
        try:
            with redirect_stdout(out):
                code = notify.main([*argv, "--config", str(self.stack)], env, sender or Stub((200, {})), now)
        finally:
            os.chdir(cwd)
        self.assertNotIn(TOKEN, out.getvalue())
        return code, out.getvalue().rstrip("\n")


class Fixtures(Base):
    def test_every_fixture_renders_to_its_text(self):
        self.assertEqual(len(NAMES), 13)
        for name, data in DATA.items():
            with self.subTest(fixture=name):
                cfg = self.cfg()
                cfg["options"]["deploy"]["health"] = data.get("config", {}).get("health", True)
                rendered = telegram.render(data["message"], cfg)
                self.assertEqual(rendered["html"], data["text"]["html"])
                self.assertEqual(rendered["plain"], data["text"]["plain"])
                self.assertEqual(rendered["method"], data["send"])

    def test_the_same_message_through_a_file(self):
        for name, data in DATA.items():
            if name in ("status", "deploy-picture-caption"):  # a status headline comes from config; the picture from a file below
                continue
            with self.subTest(fixture=name):
                cfg = self.cfg()
                cfg["options"]["deploy"]["health"] = data.get("config", {}).get("health", True)
                found = msg.from_file(self.message_file(name), cfg)
                self.assertEqual(telegram.render(found, cfg)["html"], data["text"]["html"])


class Title(Base):
    def test_cleaning(self):
        cases = {
            "2024: year in review": "2024: year in review",  # a year is not a number to strip
            "1999: the old site": "1999: the old site",
            "iPhone app crashes": "iPhone app crashes",  # only a first word without capitals is capitalised
            "tvOS app crashes": "tvOS app crashes",
            "128: add saved carts (#128)": "Add saved carts",
            "#128 feat: share a draft with a read-only link (Implements #97)": "Share a draft with a read-only link",
            "99999: five digits go": "Five digits go",
            "fix(share)!: the link": "The link",
        }
        for raw, want in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(msg.clean_title(raw), want)

    def test_a_status_line_keeps_its_commit_id(self):
        cfg = self.cfg()
        args = notify.parse(["--kind", "status", "--item", "1", "--headline-key", "pr-merged", "--commit", "ABCDEF1234",
                             "--title", "add saved carts"])
        self.assertEqual(notify.build(cfg, args, plain=True).split("\n")[1], "abcdef1 add saved carts")


class Facts(Base):
    def facts(self, facts, title="Share a draft", headline="Production is live"):
        message = {"kind": "deploy", "app": "Example App", "headline": {"text": headline, "url": "https://example.com/"}}
        return msg.kept_facts({**message, "facts": facts}, title)

    def test_repeats_are_dropped(self):
        self.assertEqual(self.facts(["v2.14.0", "v2.14.0", "6 min"], title="Share a draft (v2.14.0)"), ["6 min"])
        self.assertEqual(self.facts(["SHARE A  DRAFT", "x"]), ["x"])
        self.assertEqual(self.facts(["Example App", "Production", "again"]), ["again"])

    def test_a_fact_inside_another_text_is_kept(self):
        self.assertEqual(self.facts(["the limit is 1 s", "1 s"]), ["the limit is 1 s", "1 s"])
        self.assertEqual(self.facts(["draft!"], title="Share a draft"), ["draft!"])

    def test_fixture(self):
        text = DATA["deploy-repeated-fact"]["text"]["plain"]
        self.assertEqual(text.count("v2.14.0"), 1)


class Health(Base):
    def test_all_ok(self):
        self.assertEqual(msg.check_lines([{"name": "a", "ok": True}, {"name": "b", "ok": True, "note": "fast"}]),
                         ["All checks passed"])
        self.assertEqual(msg.check_lines([]), [])
        self.assertIn("All checks passed", DATA["deploy-health-ok"]["text"]["plain"])

    def test_health_off_hides_every_check(self):
        message = json.loads(json.dumps(DATA["deploy-health-failing"]["message"]))
        cfg = self.cfg()
        shown = telegram.render(message, cfg)["plain"]
        self.assertTrue(shown.startswith("⚠️"))
        cfg = self.cfg(options={"deploy": {"health": False}})
        self.assertFalse(cfg["options"]["deploy"]["health"])
        hidden = telegram.render(message, cfg)["plain"]
        self.assertNotIn("⚠️", hidden)
        self.assertNotIn("checks failed", hidden)
        self.assertNotIn("All checks passed", hidden)
        self.assertTrue(hidden.startswith("✅"))
        self.assertEqual(hidden.count("\n\n"), 2)  # header, how to, links; no check block


class UseLines(Base):
    def test_no_use_line(self):
        self.assertEqual(msg.use_lines("no such line"), [])
        self.assertEqual(msg.use_lines(""), [])
        self.assertEqual(msg.use_lines("Used to be fine\nuse: lower case"), [])

    def test_two_lines_and_no_third(self):
        text = "Notes\n  Use: open a draft\nUse:   tap Share\nUse: a third line\n"
        self.assertEqual(msg.use_lines(text), ["open a draft", "tap Share"])

    def test_a_use_line_is_cleaned_and_cut(self):
        self.assertEqual(len(msg.use_lines("Use: " + "x" * 300)[0]), 140)
        self.assertEqual(msg.use_lines("Use: tab\there \x07done"), ["tab here done"])

    def test_use_file_through_the_command(self):
        path = self.message_file("deploy-health-ok")
        use = self.dir / "body.md"
        use.write_text("Title\nUse: open a draft\nUse: tap Share\nUse: ignored\n")
        argv = ["--kind", "deploy", "--item", "1", "--message", str(path), "--use-file", str(use)]
        code, text = self.run_notify(argv)
        self.assertEqual(code, 0)
        self.assertIn("Try it: open a draft\ntap Share\n", text)
        self.assertNotIn("ignored", text)
        use.write_text("Title with no such line\n")
        _, bare = self.run_notify(argv)
        self.assertNotIn("Try it", bare)
        self.assertEqual(bare.count("\n\n"), text.count("\n\n") - 1)


class Picture(Base):
    def render(self, edit=None, **cfg_keys):
        message = json.loads(json.dumps(DATA["deploy-picture-caption"]["message"]))
        if edit:
            edit(message)
        return telegram.render(message, self.cfg(**cfg_keys))

    def test_sent_as_a_photo_with_the_text_as_caption(self):
        rendered = self.render()
        self.assertEqual((rendered["method"], rendered["picture"]), ("sendPhoto", "docs/share-dialog.png"))
        stub = Stub((200, {}))
        self.assertEqual(telegram.send(rendered, stub, (TOKEN, CHAT), False), 200)
        method, fields, photo = stub.calls[0]
        self.assertEqual((method, photo, fields["parse_mode"]), ("sendPhoto", PNG, "HTML"))
        self.assertEqual(fields["caption"], DATA["deploy-health-ok"]["text"]["html"])
        self.assertEqual(fields["disable_notification"], "false")
        self.assertNotIn("text", fields)

    def test_any_picture_problem_sends_the_text_alone(self):
        outside = self.dir.parent / f"outside-{self.dir.name}.png"
        outside.write_bytes(PNG)
        self.addCleanup(outside.unlink)
        (self.dir / "docs" / "link.png").symlink_to(outside)
        (self.dir / "docs" / "big.png").write_bytes(PNG + b"\0" * 200000)
        (self.dir / "docs" / "exact.png").write_bytes(PNG + b"\0" * (200000 - len(PNG)))
        (self.dir / "docs" / "fake.png").write_bytes(b"GIF89a" + PNG)
        (self.dir / "docs" / "dir.png").mkdir()
        (self.dir / "docs" / "loop.png").symlink_to("loop.png")
        want = DATA["deploy-health-ok"]["text"]
        cases = {"missing": "docs/none.png", "over 200000": "docs/big.png", "wrong magic": "docs/fake.png",
                 "dotdot": "../x.png", "dotdot inside": "docs/../docs/share-dialog.png", "absolute": str(outside),
                 "symlink out": "docs/link.png", "symlink loop": "docs/loop.png", "directory": "docs/dir.png", "not png": "docs/share-dialog.jpg"}
        for name, path in cases.items():
            with self.subTest(case=name):
                rendered = self.render(lambda m: m.update(picture={"path": path}))
                self.assertEqual((rendered["method"], rendered["photo"], rendered["picture"]), ("sendMessage", None, None))
                self.assertEqual(rendered["html"], want["html"])
                self.assertEqual(rendered["plain"], want["plain"])
        exact = self.render(lambda m: m.update(picture={"path": "docs/exact.png"}))
        self.assertEqual(exact["method"], "sendPhoto")

    def test_a_parse_error_retries_the_caption_as_plain_text(self):
        stub = Stub((400, {"description": "Bad Request: can't parse entities"}), (200, {}))
        self.assertEqual(telegram.send(self.render(), stub, (TOKEN, CHAT), True), 200)
        self.assertEqual([c[0] for c in stub.calls], ["sendPhoto", "sendPhoto"])
        self.assertNotIn("parse_mode", stub.calls[1][1])
        self.assertEqual(stub.calls[1][1]["caption"], DATA["deploy-health-ok"]["text"]["plain"])
        self.assertEqual(stub.calls[1][1]["disable_notification"], "true")
        self.assertEqual(stub.calls[1][2], PNG)

    def test_a_failed_photo_falls_back_to_the_text(self):
        stub = Stub((500, {}), (200, {}))
        self.assertEqual(telegram.send(self.render(), stub, (TOKEN, CHAT), False), 200)
        self.assertEqual([c[0] for c in stub.calls], ["sendPhoto", "sendMessage"])
        self.assertEqual(stub.calls[1][1]["text"], DATA["deploy-health-ok"]["text"]["html"])
        self.assertEqual(stub.calls[1][2], None)

    def test_a_photo_timeout_or_network_error_sends_the_text_once(self):
        want = DATA["deploy-health-ok"]["text"]
        for error in (TimeoutError("timed out"), urllib.error.URLError("timed out")):
            with self.subTest(error=type(error).__name__):
                stub = Stub(error, (200, {}))
                self.assertEqual(telegram.send(self.render(), stub, (TOKEN, CHAT), False), 200)
                self.assertEqual([c[0] for c in stub.calls], ["sendPhoto", "sendMessage"])
                self.assertEqual((stub.calls[1][1]["text"], stub.calls[1][1]["parse_mode"]), (want["html"], "HTML"))
                self.assertIsNone(stub.calls[1][2])

    def test_the_timeout_fallback_sends_what_the_failed_photo_fallback_sends(self):
        after_500, after_timeout = Stub((500, {}), (200, {})), Stub(TimeoutError("timed out"), (200, {}))
        telegram.send(self.render(), after_500, (TOKEN, CHAT), False)
        telegram.send(self.render(), after_timeout, (TOKEN, CHAT), False)
        self.assertEqual(after_timeout.calls[1], after_500.calls[1])

    def test_a_text_send_that_times_out_is_not_retried(self):
        stub = Stub(TimeoutError("timed out"), (200, {}))
        with self.assertRaises(TimeoutError):
            telegram.send(self.render(lambda m: m.pop("picture")), stub, (TOKEN, CHAT), False)
        self.assertEqual(len(stub.calls), 1)

    def test_a_photo_and_its_text_both_timing_out_stop_after_two_sends(self):
        stub = Stub(TimeoutError("timed out"), TimeoutError("timed out"), (200, {}))
        with self.assertRaises(TimeoutError):
            telegram.send(self.render(), stub, (TOKEN, CHAT), False)
        self.assertEqual([c[0] for c in stub.calls], ["sendPhoto", "sendMessage"])

    def test_a_photo_timeout_run_reports_the_text_as_sent(self):
        argv = ["--kind", "deploy", "--item", "7", "--message", str(self.message_file("deploy-picture-caption"))]
        stub = Stub(TimeoutError("timed out"), (200, {}))
        self.assertEqual(self.run_notify(argv, stub, NOTIFY_DRY_RUN="0"), (0, "notify sent"))
        self.assertEqual([c[0] for c in stub.calls], ["sendPhoto", "sendMessage"])

    def test_a_photo_and_text_timeout_run_reports_the_error_class(self):
        argv = ["--kind", "deploy", "--item", "7", "--message", str(self.message_file("deploy-picture-caption"))]
        stub = Stub(TimeoutError("timed out"), TimeoutError("timed out"))
        self.assertEqual(self.run_notify(argv, stub, NOTIFY_DRY_RUN="0"), (0, "notify failed: TimeoutError"))
        self.assertEqual(len(stub.calls), 2)

    def test_a_bad_token_or_chat_does_not_try_again(self):
        for status in (401, 403):
            stub = Stub((status, {}))
            self.assertEqual(telegram.send(self.render(), stub, (TOKEN, CHAT), False), status)
            self.assertEqual(len(stub.calls), 1)

    def test_a_long_caption_loses_whole_lines_and_ends_with_an_ellipsis(self):
        rendered = self.render(lambda m: m.update(facts=[f"Fact {n}: " + "a line that fills the caption. " * 8 for n in "ABCD"]))
        stub = Stub((200, {}))
        telegram.send(rendered, stub, (TOKEN, CHAT), False)
        caption = stub.calls[0][1]["caption"]
        self.assertLessEqual(len(visible(caption)), 1024)
        self.assertEqual(caption.split("\n")[-1], "…")
        self.assertNotIn("<a href", caption.replace('<a href="https://example.com/">Production is live</a>', ""))
        self.assertEqual(caption.count("<a "), caption.count("</a>"))
        self.assertEqual(caption.count("<b>"), caption.count("</b>"))
        self.assertNotIn("\n\n…", caption)
        lines = telegram.cut_caption("\n".join(f"line {n}" for n in range(300))).split("\n")
        self.assertEqual(lines[-1], "…")
        self.assertEqual(lines[:-1], [f"line {n}" for n in range(len(lines) - 1)])  # whole lines, from the top

    def test_the_photo_is_sent_as_a_multipart_form(self):
        body, headers = notify.multipart({"chat_id": CHAT, "caption": "hi"}, PNG)
        boundary = headers["Content-Type"].split("boundary=")[1].encode()
        self.assertEqual(body.count(b"--" + boundary), 4)  # two fields, the photo, the end
        self.assertIn(PNG, body)
        self.assertIn(b'name="photo"; filename="picture.png"', body)
        self.assertTrue(body.endswith(b"--" + boundary + b"--\r\n"))

    def test_dry_run_names_the_picture(self):
        path = self.message_file("deploy-picture-caption")
        code, text = self.run_notify(["--kind", "deploy", "--item", "1", "--message", str(path)])
        self.assertEqual(code, 0)
        self.assertEqual(text, "[picture: docs/share-dialog.png]\n" + DATA["deploy-health-ok"]["text"]["html"])


class Characters(Base):
    def test_control_characters_and_newlines_stay_on_one_line(self):
        message = json.loads(json.dumps(DATA["preview"]["message"]))
        message.update(title="Share\n\nlink\x07", facts=["v2\r\n\r\n.14", "line\u2028two"], needsYou="open\n\nit\x00",
                       howTo=["tap\n\nShare\x1b"])
        message["links"][0]["label"] = "Pull\nrequest"
        text = telegram.render(message, self.cfg())["plain"]
        lines = text.split("\n")
        self.assertEqual(lines[1], "Share link")
        self.assertEqual(lines[2], "v2 .14 · line two")
        self.assertIn("Needs you: open it", lines)
        self.assertIn("Try it: tap Share", lines)
        self.assertTrue(lines[-1].startswith("Pull request https://"))
        self.assertNotIn("\n\n\n", text)
        self.assertNotRegex(text, r"[\x00-\x09\x0b-\x1f\x7f-\x9f\u2028]")
        self.assertEqual(text.count("\n\n"), 2)  # three blocks, as the template says

    def test_scrubbing_reaches_every_field(self):
        cfg = self.cfg()
        cfg["secrets"] = ["shh-value-1"]
        dirty = "@someone 123456789012 example-owner Owner shh-value-1 " + TOKEN
        deploy = json.loads(json.dumps(DATA["deploy"]["message"]))
        deploy.update(title="Title " + dirty, facts=["Fact " + dirty], howTo=["Use " + dirty],
                      checks=[{"name": "Name " + dirty, "ok": False, "note": "Note " + dirty}])
        deploy["links"][0]["label"] = "Label " + dirty
        deploy["headline"]["text"] = "Live " + dirty
        preview = json.loads(json.dumps(DATA["preview"]["message"]))
        preview["needsYou"] = "Ask " + dirty
        for message, fields in ((deploy, ("Title", "Fact", "Use", "Name", "Note", "Label", "Live")), (preview, ("Ask",))):
            for kind in ("html", "plain"):
                text = telegram.render(message, cfg)[kind]
                for leaked in ("someone", "123456789012", "example-owner", "Owner", "shh-value-1", TOKEN, "AAFx"):
                    self.assertNotIn(leaked, text, leaked)
                for field in fields:
                    line = next(l for l in text.split("\n") if field in l)
                    self.assertTrue(all(tag in line for tag in ("[user]", "[number]", "[hidden]")), (field, line))

    def test_app_name_is_escaped_and_cleaned(self):
        message = json.loads(json.dumps(DATA["deploy"]["message"]))
        message["app"] = "Notes\x07 <App>"
        rendered = telegram.render(message, self.cfg())
        self.assertTrue(rendered["html"].startswith("✅ <b>Notes &lt;App&gt;</b> · "))
        self.assertTrue(rendered["plain"].startswith("✅ Notes <App> · "))


class Links(Base):
    BAD = ["https://evil.example.org/x", "http://example.com/x", "https://user@example.com/x", "https://example.com:8443/x",
           "https://example.com/x?api_key=abc123", "https://example.com/x?t=" + TOKEN, "https://example.com\\@evil.example.org/",
           "https://example.com/x y", "https://example.com/x​", "ftp://example.com/x", "https://" + "x" * 600]

    def test_unlisted_and_unsafe_links_are_plain_labels(self):
        for url in self.BAD:
            with self.subTest(url=url[:50]):
                message = json.loads(json.dumps(DATA["deploy"]["message"]))
                message["headline"]["url"] = url
                message["links"] = [{"label": "Pull request", "url": url}]
                rendered = telegram.render(message, self.cfg())
                self.assertNotIn("<a", rendered["html"])
                self.assertNotIn("href", rendered["html"])
                self.assertNotIn("evil", rendered["plain"] + rendered["html"])
                self.assertNotIn("https://", rendered["plain"])
                self.assertTrue(rendered["html"].split("\n")[0].endswith("Production is live"))

    def test_listed_links_stay_links(self):
        rendered = telegram.render(DATA["deploy"]["message"], self.cfg())
        self.assertEqual(rendered["html"].count('<a href="https://example.com/'), 4)
        self.assertEqual(rendered["plain"].count("https://example.com/"), 4)
        self.assertEqual(msg.https_host("HTTPS://Example.COM:443/x?a=1#b"), "example.com")
        self.assertEqual(msg.https_host("https://github.com/o/r/pull/1#issuecomment-7640204345"), "github.com")
        for bad in ("https://", "https://.com", "https://exa mple.com", "https://example.com:/", "https:/example.com",
                    "https://example.com@evil.example.org", "https://[::1]/x", "https://example.com:443:443/"):
            self.assertIsNone(msg.https_host(bad), bad)

    def test_a_host_from_the_site_url_is_the_only_addition(self):
        cfg = self.cfg(previewUrl="https://preview.example.net")
        self.assertEqual(cfg["hosts"], {"github.com", "example.com", "preview.example.net"})


class Entry(Base):
    def argv(self, name="deploy-health-ok", kind="deploy", **edits):
        path = self.message_file(name, edits.get("edit"))
        return ["--kind", kind, "--item", "7", "--message", str(path)]

    def test_dry_run_prints_the_text(self):
        for name in NAMES:
            data = DATA[name]
            if name == "status" or "picture" in data["message"]:
                continue
            with self.subTest(fixture=name):
                self.write_config(**({"options": {"deploy": {"health": data["config"]["health"]}}} if "config" in data else {}))
                code, text = self.run_notify(self.argv(name, data["message"]["kind"]))
                self.assertEqual((code, text), (0, data["text"]["html"]))

    def test_every_kind_can_be_sent(self):
        for name in ("deploy", "preview", "needs-you", "handoff", "incident", "alert"):
            with self.subTest(kind=name):
                stub = Stub((200, {}))
                self.write_config(options={"deploy": {"health": False}} if name == "deploy" else {})
                code, text = self.run_notify(self.argv(name, name), stub, NOTIFY_DRY_RUN="0")
                self.assertEqual((code, text), (0, "notify sent"))
                self.assertEqual(stub.calls[0][0], "sendMessage")
                self.assertEqual(stub.calls[0][1]["text"], DATA[name]["text"]["html"])

    def test_a_picture_is_sent_as_a_photo(self):
        stub = Stub((200, {}))
        code, text = self.run_notify(self.argv("deploy-picture-caption"), stub, NOTIFY_DRY_RUN="0")
        self.assertEqual((code, text), (0, "notify sent"))
        self.assertEqual((stub.calls[0][0], stub.calls[0][2]), ("sendPhoto", PNG))

    def test_new_kinds_are_off_by_default(self):
        cfg = notify.load_config(self.dir / "missing.json")
        self.assertEqual({k: cfg["kinds"][k] for k in ("deploy", "preview", "alert")}, dict.fromkeys(("deploy", "preview", "alert"), False))
        self.assertEqual({k: cfg["quietMode"][k] for k in ("deploy", "preview", "alert")},
                         {"deploy": "skip", "preview": "skip", "alert": "silent"})
        self.write_config(kinds={"deploy": False})
        self.assertEqual(self.run_notify(self.argv()), (0, "notify skipped: disabled"))

    def test_input_errors(self):
        path = self.message_file("deploy-health-ok")
        big = self.dir / "big.json"
        big.write_text(json.dumps(DATA["deploy-health-ok"]["message"]) + " " * 70000)
        broken = self.dir / "broken.json"
        broken.write_text('{"kind": ')
        deep = self.dir / "deep.json"
        deep.write_text("[" * 100000)
        wrong = {
            "schema": self.argv(edit=lambda m: m.update(facts=["x"] * 5)),
            "unknown key": self.argv(edit=lambda m: m.update(extra=1)),
            "no headline": self.argv(edit=lambda m: m.pop("headline")),
            "unknown headline": self.argv(edit=lambda m: m["headline"].update(text="Site is live")),
            "http headline": self.argv(edit=lambda m: m["headline"].update(url="http://example.com/")),
            "bad picture path": self.argv(edit=lambda m: m.update(picture={"path": "../x.png"})),
            "kind mismatch": ["--kind", "preview", "--item", "7", "--message", str(path)],
            "over 64 KB": ["--kind", "deploy", "--item", "7", "--message", str(big)],
            "not json": ["--kind", "deploy", "--item", "7", "--message", str(broken)],
            "too deep": ["--kind", "deploy", "--item", "7", "--message", str(deep)],
            "missing file": ["--kind", "deploy", "--item", "7", "--message", str(self.dir / "none.json")],
            "new kind without a file": ["--kind", "deploy", "--item", "7"],
            "use file without message": ["--kind", "incident", "--item", "7", "--use-file", str(path)],
            "missing use file": [*self.argv(), "--use-file", str(self.dir / "none.md")],
        }
        for name, argv in wrong.items():
            with self.subTest(case=name):
                self.assertEqual(self.run_notify(argv), (0, "ERR:input message"))
        self.assertEqual(self.run_notify(wrong["schema"], NOTIFY_FAIL_ON_ERROR="1")[0], 1)

    def test_a_headline_from_config_is_accepted_for_its_kind(self):
        edit = lambda m: m["headline"].update(text="Site is live")
        self.assertEqual(self.run_notify(self.argv(edit=edit)), (0, "ERR:input message"))
        self.write_config(headlines={"deploy": "Site is live"})
        code, text = self.run_notify(self.argv(edit=edit))
        self.assertEqual(code, 0)
        self.assertIn("Site is live", text.split("\n")[0])

    def test_app_name_comes_from_config_not_the_file(self):
        code, text = self.run_notify(self.argv(edit=lambda m: m.update(app="Other App")))
        self.assertTrue(text.startswith("✅ <b>Example App</b>"), text)

    def test_options_are_checked(self):
        bad = [{"options": {"nothing": {"health": True}}}, {"options": {"deploy": {"nothing": True}}},
               {"options": {"deploy": {"health": "no"}}}, {"options": {"deploy": {"health": 0}}},
               {"options": {"deploy": []}}, {"options": []}, {"options": {"deploy": {"health": False}, "x": {}}}]
        for keys in bad:
            with self.subTest(keys=keys):
                self.write_config(**keys)
                self.assertEqual(self.run_notify(self.argv()), (0, "ERR:config telegram.options"))
        self.write_config(options={"deploy": {}})
        self.assertEqual(notify.load_config(self.stack)["options"], {"deploy": {"health": True}})

    def test_quiet_hours(self):
        quiet = {"start": "22:00", "end": "07:00", "tz": "Europe/Berlin"}
        self.write_config(quietHours=quiet)
        night = datetime(2026, 1, 15, 22, 30, tzinfo=timezone.utc).timestamp()  # 23:30 in Berlin
        self.assertEqual(self.run_notify(self.argv(), now=night), (0, "notify skipped: quiet hours"))
        stub = Stub((200, {}))
        self.assertEqual(self.run_notify(self.argv("alert", "alert"), stub, now=night, NOTIFY_DRY_RUN="0"), (0, "notify sent"))
        self.assertEqual(stub.calls[0][1]["disable_notification"], "true")
        stub = Stub((200, {}))
        self.assertEqual(self.run_notify(self.argv("incident", "incident"), stub, now=night, NOTIFY_DRY_RUN="0"), (0, "notify sent"))
        self.assertEqual(stub.calls[0][1]["disable_notification"], "false")

    def test_dedupe_and_rate_apply_to_a_message_file(self):
        args = {"now": NOW, "NOTIFY_DRY_RUN": "0"}
        argv = [*self.argv("incident", "incident"), "--comment-id", "9"]
        self.assertEqual(self.run_notify(argv, Stub((200, {})), **args), (0, "notify sent"))
        self.assertEqual(self.run_notify(argv, Stub(), **args), (0, "notify skipped: duplicate"))

    def test_no_secrets_skips_a_photo_too(self):
        stub = Stub()
        self.assertEqual(self.run_notify(self.argv("deploy-picture-caption"), stub, secrets=False, NOTIFY_DRY_RUN="0"),
                         (0, "notify skipped: no Telegram secrets"))
        self.assertEqual(stub.calls, [])


class Standalone(Base):
    def test_runs_under_isolated_mode_from_a_copy_of_the_folder(self):
        folder = self.dir / "copy"
        shutil.copytree(SKILL, folder, ignore=shutil.ignore_patterns("__pycache__"))
        elsewhere = self.dir / "elsewhere"
        elsewhere.mkdir()
        path = self.message_file("deploy-health-ok", folder=elsewhere)
        argv = [sys.executable, "-I", str(folder / "scripts" / "notify.py"), "--kind", "deploy", "--item", "3",
                "--message", str(path), "--config", str(self.stack)]
        env = {"NOTIFY_DRY_RUN": "1", "XDG_STATE_HOME": str(self.dir / "state"), "PATH": os.environ.get("PATH", "")}
        done = subprocess.run(argv, cwd=elsewhere, env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(done.stdout.rstrip("\n"), DATA["deploy-health-ok"]["text"]["html"])

    def test_the_old_flags_still_work_under_isolated_mode(self):
        argv = [sys.executable, "-I", str(SCRIPTS / "notify.py"), "--kind", "needs-you", "--item", "4", "--headline-key", "pr",
                "--url", "https://github.com/example/app/pull/4", "--line", "Pick A or B", "--config", str(self.stack)]
        env = {"NOTIFY_DRY_RUN": "1", "XDG_STATE_HOME": str(self.dir / "state")}
        done = subprocess.run(argv, cwd=self.dir, env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.stdout.rstrip("\n"),
                         '🙋 <b>Example App</b> · <a href="https://github.com/example/app/pull/4">A PR needs you</a>\nNeeds you: Pick A or B')


class Hygiene(unittest.TestCase):
    FILES = [p for p in sorted(SCRIPTS.rglob("*.py")) if p.name not in ("notify.py", "needs_you.py")]

    def test_files_are_found(self):
        self.assertEqual({p.name for p in self.FILES}, {"message.py", "__init__.py", "telegram.py", "slack.py", "whatsapp.py"})

    def test_only_notify_opens_a_connection(self):
        for path in self.FILES:
            source = path.read_text()
            with self.subTest(file=path.name):
                for word in ("urllib", "http.client", "socket", "subprocess", "requests", "://", "os.environ", "getenv"):
                    self.assertNotIn(word, source)

    def test_no_model_name_or_secret_under_the_plugin(self):
        text = "\n".join(p.read_text() for p in PLUGIN.rglob("*") if p.is_file() and p.suffix in (".py", ".md", ".json", ".txt", ".yml"))
        self.assertIsNone(re.search(r"opus|sonnet|haiku|fable|gpt-", text, re.I))
        self.assertIsNone(re.search(r"\d{8,}:[A-Za-z0-9_-]{30,}|ghp_\w+", text))

    def test_limits_have_one_source(self):
        text = "\n".join(p.read_text() for p in self.FILES)
        for number in ("1024", "4000", "200000", "65536"):
            self.assertNotRegex(text, rf"\b{number}\b")
        self.assertEqual(sorted(msg.LIMITS), ["caption", "checkLine", "checkLines", "fileBytes", "pictureBytes", "shortFact", "text"])


if __name__ == "__main__":
    unittest.main()
