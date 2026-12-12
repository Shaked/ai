"""Keep skills short: size budget, no model ids, no secrets under plugins/."""

import json
from pathlib import Path
import re
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ALLOW = Path(__file__).with_name("budget-allow.json")

# glob under plugins/ -> (max lines, max words)
BUDGETS = {
    "*/skills/*/SKILL.md": (80, 700),
    "*/commands/*.md": (25, 250),
    "*/skills/*/references/*.md": (80, 700),
    "*/skills/*/templates/*.md": (30, 350),
    "*/agents/*.md": (20, 150),
}
DESCRIPTION_WORDS = 60
LINE_CHARS = 160
SUFFIXES = {".md", ".json", ".py", ".sh"}
MODEL_ID = re.compile(r"claude-(?:\d|[a-z]+-\d)|gpt-\d")
SECRET = re.compile(
    r"session_01[A-Za-z0-9]{6,}|\b\d{8,10}:[A-Za-z0-9_-]{30,}\b"
    r"|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}"
    r"|xox[bap]-|-100\d{9,13}\b|\bchat[_ ]?id\W{1,3}-?\d{6,}"
)


def description(text):
    match = re.match(r"---\n(.*?)\n---", text, re.DOTALL)
    if not match:
        return ""
    lines = match.group(1).splitlines()
    for i, line in enumerate(lines):
        if line.startswith("description:"):
            parts = [line[len("description:"):].strip()]
            for more in lines[i + 1:]:
                if not more.startswith((" ", "\t")):
                    break
                parts.append(more.strip())
            return " ".join(parts).lstrip(">|-").strip()
    return ""


def long_lines(text):
    count, fenced = 0, False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
        elif not fenced and not line.startswith("|") and len(line) > LINE_CHARS:
            count += 1
    return count


def size_problems(root):
    """Yield (path, measure, value, limit) for each budget miss."""
    plugins = root / "plugins"
    for pattern, (max_lines, max_words) in BUDGETS.items():
        for path in sorted(plugins.glob(pattern)):
            text = path.read_text()
            rel = path.relative_to(root).as_posix()
            checks = [
                ("lines", len(text.splitlines()), max_lines),
                ("words", len(text.split()), max_words),
            ]
            if path.name == "SKILL.md":
                checks.append(("description words", len(description(text).split()), DESCRIPTION_WORDS))
                checks.append(("long lines", long_lines(text), 0))
            for measure, value, limit in checks:
                if value > limit:
                    yield rel, measure, value, limit


def text_problems(root):
    """Yield (path, measure, value, limit) for model ids and secrets."""
    plugins = root / "plugins"
    for path in sorted(plugins.rglob("*")):
        if not path.is_file() or path.suffix not in SUFFIXES:
            continue
        rel = path.relative_to(root).as_posix()
        is_agent = path.suffix == ".md" and path.parent.name == "agents"
        for number, line in enumerate(path.read_text().splitlines(), 1):
            alias_line = is_agent and line.startswith("model:")
            for regex, measure in ((MODEL_ID, "model id"), (SECRET, "secret")):
                if alias_line and regex is MODEL_ID and not regex.search(line):
                    continue
                match = regex.search(line)
                if match:
                    yield f"{rel}:{number}", measure, match.group(0), "none allowed"


def check(root, allow):
    """Return failure messages. allow maps path -> {"reason", "over": [measure]}."""
    failures = []
    seen = {}
    for rel, measure, value, limit in size_problems(root):
        entry = allow.get(rel)
        if entry and measure in entry.get("over", []):
            seen.setdefault(rel, set()).add(measure)
            continue
        failures.append(f"{rel}: {measure} is {value}, limit {limit}")
    for path, measure, value, limit in text_problems(root):
        failures.append(f"{path}: {measure} {value!r}, limit {limit}")
    for rel, entry in allow.items():
        if not (root / rel).is_file():
            failures.append(f"{rel}: stale allow entry, file is gone")
        else:
            for measure in entry.get("over", []):
                if measure not in seen.get(rel, set()):
                    failures.append(f"{rel}: stale allow entry, {measure} is now inside the budget")
    return failures


class RepositoryBudget(unittest.TestCase):
    def test_repository(self):
        failures = check(ROOT, json.loads(ALLOW.read_text()))
        self.assertFalse(failures, "\n" + "\n".join(failures))


class BudgetRules(unittest.TestCase):
    def tree(self, files):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for name, text in files.items():
            path = root / "plugins" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        return root

    LONG = "x\n" * 30
    COMMAND = "plug/commands/c.md"

    def test_over_limit_fails(self):
        root = self.tree({self.COMMAND: self.LONG})
        self.assertEqual(check(root, {}), [f"plugins/{self.COMMAND}: lines is 30, limit 25"])

    def test_model_id_fails(self):
        samples = ["claude-opus-5", "claude-3-5-sonnet-20241022", "gpt-4o", "gpt-5"]
        for sample in samples:
            with self.subTest(sample=sample):
                root = self.tree({"plug/notes.md": f"use {sample} here\n"})
                self.assertIn("model id", check(root, {})[0])

    def test_agent_alias_passes(self):
        root = self.tree({"plug/agents/a.md": "---\nmodel: haiku\n---\nhi\n"})
        self.assertEqual(check(root, {}), [])

    def test_agent_alias_line_still_scanned_for_secrets(self):
        root = self.tree({"plug/agents/a.md": "---\nmodel: haiku # ghp_" + "a" * 24 + "\n---\n"})
        self.assertIn("secret", check(root, {})[0])

    def test_token_fails(self):
        samples = [
            "ghp_" + "a" * 24, "gho_" + "a" * 24, "ghs_" + "a" * 24, "github_pat_" + "a" * 24,
            "sk-" + "a" * 24, "sk-ant-api03-" + "a" * 24, "sk-proj-" + "a" * 24,
            "xoxb-123", "session_01ABCdef123", "123456789:" + "a" * 30,
            "-1001234567890", "chat_id: 123456789",
        ]
        for sample in samples:
            with self.subTest(sample=sample):
                root = self.tree({"plug/run.sh": f"T={sample}\n"})
                self.assertIn("secret", check(root, {})[0])

    def test_plain_words_pass(self):
        text = "claude-code-remote claude-api gpt-oss session_id sk-learn chat id\n"
        self.assertEqual(check(self.tree({"plug/notes.md": text}), {}), [])

    def test_allowed_over_limit_passes(self):
        root = self.tree({self.COMMAND: self.LONG})
        allow = {f"plugins/{self.COMMAND}": {"reason": "trim planned", "over": ["lines"]}}
        self.assertEqual(check(root, allow), [])

    def test_stale_entry_fails(self):
        root = self.tree({self.COMMAND: "short\n"})
        allow = {
            f"plugins/{self.COMMAND}": {"reason": "old", "over": ["lines"]},
            "plugins/plug/commands/gone.md": {"reason": "old", "over": ["lines"]},
        }
        failures = check(root, allow)
        self.assertEqual(len(failures), 2)
        self.assertTrue(all("stale" in f for f in failures))


if __name__ == "__main__":
    unittest.main()
