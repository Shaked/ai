"""Offline checks for the permissions hook: allow or fall through, never deny. No network, no secrets."""

import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

PLUGIN = Path(__file__).resolve().parents[1] / "plugins" / "permissions"
SCRIPT = PLUGIN / "skills" / "permissions" / "scripts" / "permissions.py"
CASES = json.loads((Path(__file__).with_name("permissions") / "cases.json").read_text())
CFG = CASES["config"]


def load():
    spec = importlib.util.spec_from_file_location("permissions", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


perm = load()


class Cases(unittest.TestCase):
    def test_counts(self):
        sql = CASES["sql"]
        self.assertGreaterEqual(len(sql), 30)
        self.assertGreaterEqual(sum(c["allow"] for c in sql), 10)
        self.assertGreaterEqual(sum(not c["allow"] for c in sql), 20)
        self.assertGreaterEqual(len(CASES["shell"]), 20)

    def test_sql(self):
        for case in CASES["sql"]:
            with self.subTest(case["id"]):
                self.assertEqual(perm.decide("mcp__db__run_sql", {"sql": case["sql"]}, CFG), case["allow"])

    def test_shell(self):
        for case in CASES["shell"]:
            with self.subTest(case["id"]):
                self.assertEqual(perm.decide("Bash", {"command": case["command"]}, CFG), case["allow"])

    def test_tools(self):
        for case in CASES["tools"]:
            with self.subTest(case["id"]):
                self.assertEqual(perm.decide(case["tool"], case["input"], CFG), case["allow"])

    def test_no_config_never_allows(self):
        self.assertFalse(perm.decide("Bash", {"command": "git status"}, None))
        self.assertFalse(perm.decide("Bash", "git status", CFG))


class Hook(unittest.TestCase):
    def run_hook(self, call, project):
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": project}), \
                mock.patch("sys.stdin", io.StringIO(json.dumps(call) if not isinstance(call, str) else call)), \
                mock.patch("sys.stdout", out):
            self.assertEqual(perm.main(["permissions.py"]), 0)
        return out.getvalue()

    def project(self, cfg):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        if cfg is not None:
            Path(tmp.name, ".claude").mkdir()
            Path(tmp.name, ".claude", "permissions.json").write_text(cfg)
        return tmp.name

    def test_allow_output(self):
        out = json.loads(self.run_hook({"tool_name": "Bash", "tool_input": {"command": "git status"}},
                                       self.project(json.dumps(CFG))))
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "allow")

    def test_falls_through_silently(self):
        root = self.project(json.dumps(CFG))
        for call in ({"tool_name": "Bash", "tool_input": {"command": "rm -rf x"}}, {"tool_name": "Bash"}, "not json", "[]"):
            with self.subTest(call=call):
                self.assertEqual(self.run_hook(call, root), "")

    def test_never_denies(self):
        root = self.project(json.dumps(CFG))
        for case in CASES["shell"]:
            out = self.run_hook({"tool_name": "Bash", "tool_input": {"command": case["command"]}}, root)
            self.assertTrue(out == "" or json.loads(out)["hookSpecificOutput"]["permissionDecision"] == "allow")

    def test_inert_without_valid_config(self):
        call = {"tool_name": "Bash", "tool_input": {"command": "git status"}}
        for cfg in (None, "{", "[]", '{"commands": 5}', '{"sql": {"tools": []}}'):
            with self.subTest(cfg=cfg):
                self.assertEqual(self.run_hook(call, self.project(cfg)), "")


class Rules(unittest.TestCase):
    def test_claude_rules_name_only_the_role_tool(self):
        self.assertEqual(json.loads(perm.rules("claude", CFG)), {"permissions": {"allow": ["mcp__db__run_sql_readonly"]}})
        self.assertEqual(json.loads(perm.rules("claude", {})), {"permissions": {"allow": []}})

    def test_codex_rules_skip_unparsable_commands(self):
        out = perm.rules("codex", {"commands": ["a | b", "npm run lint"]})
        self.assertNotIn("null", out)
        self.assertIn('prefix_rule(pattern=["npm", "run", "lint"], decision="allow")', out)
        self.assertNotIn('"a"', out)

    def test_codex_rules_are_prefix_rules(self):
        lines = perm.rules("codex", CFG).splitlines()
        self.assertIn('prefix_rule(pattern=["git", "status"], decision="allow")', lines)
        self.assertIn('prefix_rule(pattern=["python3", "evals/run.py", "--check"], decision="allow")', lines)
        self.assertTrue(all(line.startswith("prefix_rule(") for line in lines))


if __name__ == "__main__":
    unittest.main()
