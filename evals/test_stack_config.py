import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "plugins/shaked-stack/skills/setup/scripts/stack-config.py"


def run(*args):
    p = subprocess.run([sys.executable, "-I", str(SCRIPT), *args], capture_output=True, text=True)
    return p.returncode, p.stdout


class StackConfigTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = str(Path(self.dir.name) / ".claude/stack.json")

    def init(self):
        return run("init", "--path", self.path, "--repo", "o/r", "--owner-login", "me", "--owner-name", "Me")

    def edit(self, fn):
        cfg = json.loads(Path(self.path).read_text())
        fn(cfg)
        Path(self.path).write_text(json.dumps(cfg))

    def test_init_then_check_ok(self):
        self.assertEqual(self.init()[0], 0)
        self.assertEqual(run("check", "--path", self.path), (0, "ok\n"))

    def test_init_never_overwrites(self):
        Path(self.path).parent.mkdir(parents=True)
        Path(self.path).write_text('{"repo": "keep"}')
        code, out = self.init()
        self.assertNotEqual(code, 0)
        self.assertIn("ownerLogin", out)
        self.assertEqual(Path(self.path).read_text(), '{"repo": "keep"}')

    def test_check_refuses_unknown_and_allow_keys(self):
        self.init()
        self.edit(lambda c: c.update(extra=1))
        self.assertIn("ERR:config extra", run("check", "--path", self.path)[1])
        self.edit(lambda c: (c.pop("extra"), c["telegram"].update(AllowAll=True)))
        code, out = run("check", "--path", self.path)
        self.assertNotEqual(code, 0)
        self.assertIn("ERR:config AllowAll", out)

    def test_check_refuses_missing_tier_and_bad_value(self):
        self.init()
        self.edit(lambda c: c["roles"].update(poll="nope"))
        self.assertIn("ERR:config roles.poll->nope", run("check", "--path", self.path)[1])
        self.edit(lambda c: c["roles"].update(poll="bad value!"))
        self.assertIn("ERR:config roles.poll", run("check", "--path", self.path)[1])

    def test_render_sorted_and_stable(self):
        self.init()
        code, out = run("render-rule", "--path", self.path)
        self.assertEqual(code, 0)
        lines = [l for l in out.splitlines() if "(Claude Code)" in l]
        self.assertEqual(lines, [
            "child: sonnet (Claude Code), Terra (Codex)",
            "planner: fable (Claude Code), inherit-parent (Codex)",
            "poll: haiku (Claude Code), Luna (Codex)",
            "validator: opus (Claude Code), Sol (Codex)",
        ])
        self.assertEqual(run("render-rule", "--path", self.path), (0, out))

    def test_codex_planner_inherits(self):
        self.init()
        code, out = run("render-rule", "--path", self.path, "--runtime", "codex")
        self.assertEqual(code, 0)
        self.assertIn("planner: fable (Claude Code), inherit-parent (Codex)", out)


if __name__ == "__main__":
    unittest.main()
