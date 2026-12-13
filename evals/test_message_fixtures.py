"""Check each message fixture of telegram-updates against its template. Offline; no sending code is used."""

import html
import json
from pathlib import Path
import re
import unittest

PLUGIN = Path(__file__).resolve().parents[1] / "plugins" / "telegram-updates"
SKILL = PLUGIN / "skills" / "telegram-updates"
SCHEMA = json.loads((SKILL / "references" / "message.schema.json").read_text())
FIXTURES = PLUGIN / "fixtures" / "messages"
NAMES = [
    "deploy", "preview", "needs-you", "handoff", "incident", "alert", "status", "deploy-health-ok",
    "deploy-health-failing", "deploy-no-use-line", "deploy-picture-caption", "deploy-title-cleaning",
    "deploy-repeated-fact",
]
KINDS = SCHEMA["x-kinds"]
SHORT, CHECK_LINES, CAPTION = 40, 3, 1024
PREFIX = r"(?:feat|fix|chore|docs|refactor|perf|test|ci|build|style|revert)(?:\([^)]*\))?!?:"
NUMBER = re.compile(r"#\d+|\bPR ?\d+|\b(?:pull request|issue) \d+", re.I)


def clean_title(raw):
    title = raw.strip()
    steps = (
        r"^(?:\(#\d+\)|#\d+:?|\d+:)\s*",
        rf"^{PREFIX}\s*",
        r"\s*\((?:implements|closes|fixes|resolves)\b[^)]*\)$",
        r"\s*\(#\d+\)$",
        r"\s*(?:closes|fixes|resolves|implements)\s+#\d+$",
    )
    while True:
        before = title
        for step in steps:
            title = re.sub(step, "", title, flags=re.I)
        if title == before:
            break
    return (title[:1].upper() + title[1:])[:120].rstrip()


def kept_facts(message, title):
    kept, seen = [], [message["app"], message["headline"]["text"], title]
    for fact in message.get("facts", []):
        low = fact.lower()
        if not any(low in other.lower() for other in seen if other):
            kept.append(fact)
            seen.append(fact)
    return kept


def fact_lines(facts):
    lines, run = [], []
    for fact in facts + [None]:
        if fact is not None and len(fact) <= SHORT:
            run.append(fact)
            continue
        if run:
            lines.append(" · ".join(run))
            run = []
        if fact is not None:
            lines.append(fact)
    return lines


def check_lines(checks):
    if not checks:
        return []
    failed = [c for c in checks if not c["ok"]]
    if not failed:
        return ["All checks passed"]
    lines = [(c["name"] + (": " + c["note"] if c.get("note") else ""))[:100] for c in failed[:CHECK_LINES]]
    if len(failed) > CHECK_LINES:
        lines.append(f"and {len(failed) - CHECK_LINES} more")
    return lines


def render(message, template, plain=False):
    """Fill a template from message data. Returns the text of one channel message."""
    kind = KINDS[message["kind"]]
    failed = sum(1 for c in message.get("checks", []) if not c["ok"])
    emoji, headline = kind["emoji"], message["headline"]["text"]
    if failed and "failed" in kind:
        emoji = kind["failed"]["emoji"]
        headline += kind["failed"]["suffix"][failed > 1].format(n=failed)
    title = clean_title(message.get("title", ""))
    esc = (lambda text: text) if plain else (lambda text: html.escape(text, quote=False))

    def link(text, url):
        return f"{text} {url}" if plain else f'<a href="{html.escape(url)}">{esc(text)}</a>'

    how = [("Try it: " if i == 0 else "") + t for i, t in enumerate(message.get("howTo", []))]
    slots = {
        "emoji": [emoji],
        "app": [message["app"] if plain else f"<b>{esc(message['app'])}</b>"],
        "headline": [link(headline, message["headline"]["url"])],
        "headline+title": [link(f"{headline}: {title}", message["headline"]["url"])],
        "title": [esc(title)] if title else [],
        "facts": [esc(t) for t in fact_lines(kept_facts(message, title))],
        "needsYou": [esc("Needs you: " + message["needsYou"])] if message.get("needsYou") else [],
        "howTo": [esc(t) for t in how],
        "checks": [esc(t) for t in check_lines(message.get("checks", []))],
        "links": [" · ".join(link(x["label"], x["url"]) for x in message.get("links", []))] if message.get("links") else [],
    }
    blocks = []
    for block in template.rstrip("\n").split("\n\n"):
        lines = []
        for line in block.split("\n"):
            whole = re.fullmatch(r"\{([^}]+)\}", line)
            if whole:
                lines += slots[whole.group(1)]
            else:  # a mixed line holds only one-line slots
                lines.append(re.sub(r"\{([^}]+)\}", lambda m: slots[m.group(1)][0], line))
        if lines:
            blocks.append(lines)
    if sum(len(b) for b in blocks) <= 3:
        return "\n".join(line for b in blocks for line in b)
    return "\n\n".join("\n".join(b) for b in blocks)


def problems(value, schema, path="message"):
    """Tiny validator for the schema keywords the message schema uses."""
    out = []
    if "enum" in schema and value not in schema["enum"]:
        out.append(f"{path}: not one of {schema['enum']}")
    kinds = {"object": dict, "array": list, "string": str, "boolean": bool}
    if "type" in schema and not isinstance(value, kinds[schema["type"]]):
        return out + [f"{path}: expected {schema['type']}"]
    if isinstance(value, str):
        if len(value) > schema.get("maxLength", len(value)):
            out.append(f"{path}: longer than {schema['maxLength']}")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            out.append(f"{path}: does not match {schema['pattern']}")
    if isinstance(value, list):
        if len(value) > schema.get("maxItems", len(value)):
            out.append(f"{path}: more than {schema['maxItems']} items")
        for i, item in enumerate(value):
            out += problems(item, schema.get("items", {}), f"{path}[{i}]")
    if isinstance(value, dict):
        props = schema.get("properties", {})
        out += [f"{path}.{k}: missing" for k in schema.get("required", []) if k not in value]
        if schema.get("additionalProperties") is False:
            out += [f"{path}.{k}: unknown" for k in value if k not in props]
        for key, sub in props.items():
            if key in value:
                out += problems(value[key], sub, f"{path}.{key}")
    return out


def visible(text):
    return html.unescape(re.sub(r"<[^>]+>", "", text))


class Fixtures(unittest.TestCase):
    def setUp(self):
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
            self.assertEqual(problems(message, SCHEMA), [])

    def test_text_is_the_template_filled_with_the_data(self):
        for _, _, message, text in self.each():
            template = self.templates[message["kind"]]
            self.assertEqual(render(message, template), text["html"])
            self.assertEqual(render(message, template, plain=True), text["plain"])

    def test_html_and_plain_say_the_same(self):
        for _, _, _, text in self.each():
            self.assertEqual(visible(text["html"]).count("\n"), text["plain"].count("\n"))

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
                self.assertIsNone(NUMBER.search(clean_title(message["title"])))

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
                self.assertEqual(clean_title(raw), want)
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
