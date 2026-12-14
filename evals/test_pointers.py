import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
STACK = ROOT / "plugins/shaked-stack/stack.json"
POINTER = re.compile(r"Read ([a-z0-9][a-z0-9-]*)'s\s+((?:`[^`\n]+`[\s,]*(?:and\s+)?)+)SKILL\.md")
# A sentence ends after . ! ? or ; plus whitespace, at a blank line, or before a list item or heading.
BOUNDARY = re.compile(r"(?<=[.!?;])(?<!\b[a-z]\.[a-z]\.)\s+|\n\s*\n|\n(?=\s*(?:[-*+]\s|\d+[.)]\s|#))")


def required():
    items = json.loads(STACK.read_text())["requires"]
    return {(i["set"], n) for i in items if "set" in i for n in i["skills"]}


def pointers():
    found = []
    for path in sorted((ROOT / "plugins").rglob("*.md")):
        text = path.read_text()
        for m in POINTER.finditer(text):
            for name in re.findall(r"`([^`]+)`", m.group(2)):
                found.append((path.relative_to(ROOT).as_posix(), m.group(1), name))
    return found


def sentences(text):
    """Yield (line, sentence) for each sentence of text, flattened to one line. A sentence may wrap
    across lines, so a word such as "refuses" never hides the rest of its sentence."""
    start = 0
    for m in [*BOUNDARY.finditer(text), None]:
        end = len(text) if m is None else m.start()
        chunk = text[start:end]
        flat = " ".join(chunk.split())
        if flat:
            first = start + len(chunk) - len(chunk.lstrip())
            yield text.count("\n", 0, first) + 1, flat
        if m is not None:
            start = m.end()


def skill_tool_violations(text, req):
    """Sentences that send an outside skill (a set or skill name from requires) to the Skill tool."""
    groups = {g for g, _ in req}
    names = {n for _, n in req}
    for line, sentence in sentences(text):
        lower = sentence.lower()
        if "skill tool" in lower and set(re.findall(r"[a-z0-9-]+", lower)) & (groups | names):
            yield line, sentence


class PointerTest(unittest.TestCase):
    def test_pointers_exist(self):
        self.assertTrue(pointers())

    def test_shim_is_a_pointer(self):
        shim = ROOT / "plugins/telegram-updates"
        files = sorted(p.relative_to(shim).as_posix() for p in shim.rglob("*") if p.is_file())
        self.assertEqual(files, [".claude-plugin/plugin.json", ".codex-plugin/plugin.json", "changelog.json", "skills/telegram-updates/SKILL.md"])
        self.assertIn("owner-updates", (shim / "skills/telegram-updates/SKILL.md").read_text())

    def test_each_pointer_is_a_required_skill(self):
        req = required()
        for path, group, name in pointers():
            self.assertIn((group, name), req, f"{path} points at {group}:{name}, missing from stack.json requires")

    def test_no_file_tells_outside_skills_to_use_the_skill_tool(self):
        req = required()
        found = [
            f"{path.relative_to(ROOT)}:{line}: {sentence}"
            for path in sorted((ROOT / "plugins").rglob("*.md"))
            for line, sentence in skill_tool_violations(path.read_text(), req)
        ]
        self.assertEqual(found, [], "these sentences send an outside skill to the Skill tool")

    def test_refuses_does_not_hide_a_sentence(self):
        req = required()
        _, name = sorted(req)[0]
        text = f"Use the Skill tool for {name}; it refuses X.\n"
        self.assertTrue(list(skill_tool_violations(text, req)))

    def test_a_sentence_wrapped_across_lines_is_checked(self):
        req = required()
        _, name = sorted(req)[0]
        self.assertTrue(list(skill_tool_violations(f"Use the Skill tool\nfor {name}.\n", req)))

    def test_a_name_in_another_sentence_is_not_a_violation(self):
        req = required()
        _, name = sorted(req)[0]
        self.assertEqual(list(skill_tool_violations(f"The Skill tool refuses most. Read {name}.\n", req)), [])

    def test_an_abbreviation_does_not_split_a_skill_tool_sentence(self):
        req = required()
        _, name = sorted(req)[0]
        self.assertTrue(list(skill_tool_violations(f"Use the Skill tool, e.g. for {name}.\n", req)))


if __name__ == "__main__":
    unittest.main()
