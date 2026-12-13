import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
STACK = ROOT / "plugins/shaked-stack/stack.json"
POINTER = re.compile(r"Read ([a-z0-9][a-z0-9-]*)'s\s+((?:`[^`\n]+`[\s,]*(?:and\s+)?)+)SKILL\.md")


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


class PointerTest(unittest.TestCase):
    def test_pointers_exist(self):
        self.assertTrue(pointers())

    def test_each_pointer_is_a_required_skill(self):
        req = required()
        for path, group, name in pointers():
            self.assertIn((group, name), req, f"{path} points at {group}:{name}, missing from stack.json requires")

    def test_no_file_tells_outside_skills_to_use_the_skill_tool(self):
        req = required()
        groups = {g for g, _ in req}
        names = {n for _, n in req}
        for path in sorted((ROOT / "plugins").rglob("*.md")):
            for i, line in enumerate(path.read_text().splitlines(), 1):
                if "skill tool" not in line.lower() or "refuses" in line:
                    continue
                words = set(re.findall(r"[a-z0-9-]+", line.lower()))
                self.assertFalse(words & (groups | names), f"{path.relative_to(ROOT)}:{i} sends an outside skill to the Skill tool")


if __name__ == "__main__":
    unittest.main()
