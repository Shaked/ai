"""Check each message fixture of telegram-updates against its template. Offline; no sending code is used."""

import html
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
import unittest

PLUGIN = Path(__file__).resolve().parents[1] / "plugins" / "telegram-updates"
SKILL = PLUGIN / "skills" / "telegram-updates"
sys.path.insert(0, str(SKILL / "scripts"))
import message as msg  # noqa: E402
from channels import telegram  # noqa: E402

SCHEMA = msg.SCHEMA
FIXTURES = PLUGIN / "fixtures" / "messages"
PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360000002000001e221bc330000000049454e44ae426082")
NAMES = [
    "deploy", "preview", "needs-you", "handoff", "incident", "alert", "status", "deploy-health-ok",
    "deploy-health-failing", "deploy-no-use-line", "deploy-picture-caption", "deploy-title-cleaning",
    "deploy-repeated-fact",
]
KINDS = SCHEMA["x-kinds"]
CAPTION, CHECK_LINES = msg.LIMITS["caption"], msg.LIMITS["checkLines"]
NUMBER = re.compile(r"#\d+|\bPR ?\d+|\b(?:pull request|issue) \d+", re.I)


def config(fixture, root):
    """What notify.load_config gives for siteUrl https://example.com, plus the fixture's own config."""
    options = {"deploy": {"health": fixture.get("config", {}).get("health", True)}}
    return {"app": "Example App", "ownerLogin": "", "ownerName": "", "secrets": [], "hosts": {"github.com", "example.com"},
            "headlines": fixture.get("config", {}).get("headlines", {}), "options": options, "root": root}


def visible(text):
    return html.unescape(re.sub(r"<[^>]+>", "", text))


class Fixtures(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, True)
        (self.root / "docs").mkdir()
        (self.root / "docs" / "share-dialog.png").write_bytes(PNG)
        self.data = {n: json.loads((FIXTURES / f"{n}.json").read_text()) for n in NAMES}
        self.templates = {k: (SKILL / "templates" / f"{k}.txt").read_text() for k in KINDS}

    def each(self):
        for name, data in self.data.items():
            with self.subTest(fixture=name):
                yield name, data, data["message"], data["text"]

    def test_every_fixture_file_is_listed(self):
        self.assertEqual(sorted(p.stem for p in FIXTURES.glob("*.json")), sorted(NAMES))

    def test_one_template_per_kind_with_known_slots(self):
        self.assertEqual(sorted(p.stem for p in (SKILL / "templates").glob("*.txt")), sorted(KINDS))
        known = {"emoji", "app", "headline", "headline+title", "title", "facts", "needsYou", "howTo", "checks", "links"}
        for kind, text in self.templates.items():
            with self.subTest(kind=kind):
                self.assertTrue(text.startswith("{emoji} {app} · {headline"))
                self.assertLessEqual(set(re.findall(r"\{([^}]+)\}", text)), known)
                self.assertNotIn("\n\n\n", text)
                self.assertFalse(text.endswith("\n\n"))

    def test_message_data_matches_schema(self):
        for _, _, message, _ in self.each():
            self.assertEqual(msg.problems(message, SCHEMA), [])

    def test_text_is_the_template_filled_with_the_data(self):
        for _, data, message, text in self.each():
            rendered = telegram.render(message, config(data, self.root))
            self.assertEqual(rendered["html"], text["html"])
            self.assertEqual(rendered["plain"], text["plain"])
            self.assertEqual(rendered["method"], data["send"])

    def test_html_and_plain_say_the_same(self):
        for _, _, _, text in self.each():
            self.assertEqual(visible(text["html"]), re.sub(r" https://\S+", "", text["plain"]))

    def test_layout_rules(self):
        for _, _, message, text in self.each():
            for key, body in text.items():
                lines = body.split("\n")
                self.assertNotEqual(lines[0], "")
                self.assertNotEqual(lines[-1], "")
                self.assertNotIn("\n\n\n", body)
                if len(lines) - lines.count("") <= 3:
                    self.assertNotIn("", lines, key)
                self.assertTrue(lines[0].startswith(KINDS[message["kind"]]["emoji"]) or lines[0].startswith("⚠️"))
                self.assertEqual(visible(body).count(message["app"]), 1, key)

    def test_no_number_in_a_headline_or_title(self):
        for _, _, message, text in self.each():
            self.assertIsNone(NUMBER.search(message["headline"]["text"]))
            self.assertIsNone(NUMBER.search(visible(text["plain"]).split("\n")[0].split(" https://")[0]))
            if message.get("title"):
                self.assertIsNone(NUMBER.search(msg.clean_title(message["title"])))

    def test_each_fact_once(self):
        for _, _, message, text in self.each():
            for fact in message.get("facts", []):
                self.assertEqual(text["plain"].count(fact), 1, fact)
            versions = re.findall(r"\bv\d+\.\d+\.\d+\b", text["plain"])
            self.assertEqual(len(versions), len(set(versions)))

    def test_default_headline_words(self):
        for _, _, message, _ in self.each():
            words = KINDS[message["kind"]]["headline"]
            if words:
                self.assertIn(message["headline"]["text"], words)

    def test_title_cleaning(self):
        cases = {
            "#128 feat: share a draft with a read-only link (Implements #97)": "Share a draft with a read-only link",
            "(#128) fix(share): link opens twice": "Link opens twice",
            "128: add saved carts (#128)": "Add saved carts",
            "Chore!: tidy the menu Closes #97": "Tidy the menu",
            "#9 docs: Update the guide (Implements #5, #6)": "Update the guide",
            "Note: keep this prefix": "Note: keep this prefix",
            "x" * 200: "X" + "x" * 119,
        }
        for raw, want in cases.items():
            with self.subTest(raw=raw[:30]):
                self.assertEqual(msg.clean_title(raw), want)
        self.assertEqual(visible(self.data["deploy-title-cleaning"]["text"]["plain"]).split("\n")[1], "Share a draft with a read-only link")

    def test_health_lines(self):
        ok = self.data["deploy-health-ok"]["text"]["plain"].split("\n")
        self.assertIn("All checks passed", ok)
        failing = self.data["deploy-health-failing"]
        lines = failing["text"]["plain"].split("\n\n")[-1].split("\n")
        self.assertEqual(len(lines), CHECK_LINES + 2)
        self.assertEqual(lines[CHECK_LINES], "and 2 more")
        self.assertTrue(failing["text"]["plain"].startswith("⚠️"))
        self.assertIn("Production is live, 5 checks failed", failing["text"]["plain"])
        self.assertNotIn("All checks passed", failing["text"]["plain"])

    def test_no_use_line_means_no_try_it_block(self):
        data = self.data["deploy-no-use-line"]
        self.assertEqual(data["message"]["howTo"], [])
        self.assertNotIn("Try it", data["text"]["plain"])
        self.assertEqual(data["text"]["plain"].count("\n\n"), 1)

    def test_picture_is_sent_with_the_same_text_as_caption(self):
        photo, base = self.data["deploy-picture-caption"], self.data["deploy-health-ok"]
        self.assertEqual(photo["send"], "sendPhoto")
        self.assertEqual({k: v for k, v in photo["message"].items() if k != "picture"}, base["message"])
        self.assertEqual(photo["text"], base["text"])
        self.assertLess(len(visible(photo["text"]["html"])), CAPTION)
        self.assertEqual({d["send"] for n, d in self.data.items() if "picture" not in d["message"]}, {"sendMessage"})

    def test_status_headline_comes_from_config(self):
        status = self.data["status"]
        config = status["config"]
        self.assertEqual(status["message"]["headline"]["text"], config["headlines"][config["headlineKey"]])


if __name__ == "__main__":
    unittest.main()
