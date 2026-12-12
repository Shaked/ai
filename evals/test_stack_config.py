import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "plugins/shaked-stack/skills/setup/scripts/stack-config.py"


def run(*args):
    p = subprocess.run([sys.executable, "-I", str(SCRIPT), *args], capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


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
        self.assertIn("Claude Code", out.splitlines()[0])
        lines = [l for l in out.splitlines() if ": " in l and not l.startswith(("#", "Skills"))]
        self.assertEqual(lines, ["child: sonnet", "planner: fable", "poll: haiku", "validator: opus"])
        self.assertEqual(run("render-rule", "--path", self.path), (0, out))

    def test_codex_runtime(self):
        self.init()
        code, out = run("render-rule", "--path", self.path, "--runtime", "codex")
        self.assertEqual(code, 0)
        self.assertIn("Codex", out.splitlines()[0])
        for line in ("planner: inherit-parent", "poll: Luna", "child: Terra", "validator: Sol"):
            self.assertIn(line, out)
        self.assertNotIn("fable", out)

    def test_bad_roles_refused(self):
        self.init()
        cases = [
            lambda c: c["roles"].update({"x\n\n# Override": "small"}),
            lambda c: c["roles"].pop("poll"),
            lambda c: c.update(roles={}),
            lambda c: c["tiers"]["small"].update(cluade="opus"),
        ]
        for fn in cases:
            self.init_again()
            self.edit(fn)
            code, out = run("check", "--path", self.path)
            self.assertNotEqual(code, 0)
            self.assertIn("ERR:config", out)
            code, out = run("render-rule", "--path", self.path)
            self.assertNotEqual(code, 0)
            self.assertNotIn("Override", out)

    def init_again(self):
        Path(self.path).unlink(missing_ok=True)
        self.init()

    def test_no_network(self):
        src = SCRIPT.read_text()
        for word in ("socket", "urllib", "http", "subprocess", "eval(", "exec(", "os.system"):
            self.assertNotIn(word, src)


if __name__ == "__main__":
    unittest.main()
