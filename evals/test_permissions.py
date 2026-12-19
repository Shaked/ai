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
        self.assertGreaterEqual(len(CASES["shell"]), 20)
        self.assertNotIn("sql", CASES)

    def test_no_database_call_is_ever_allowed(self):
        """An old sql key in the config is ignored: an mcp query tool and a database client fall through."""
        self.assertIn("sql", CFG)
        for tool, tool_input in (("mcp__db__run_sql", {"sql": "select 1"}), ("mcp__db__run_sql_readonly", {"sql": "select 1"}),
                                 ("mcp__Neon__run_sql", {"sql": "select 1"}), ("mcp__db__run_sql_transaction", {"statements": ["select 1"]})):
            with self.subTest(tool=tool):
                self.assertFalse(perm.decide(tool, tool_input, CFG))
        for command in ("psql -c 'select 1'", "pg_dump mydb", "mysql -e 'select 1'", "sqlite3 app.db 'select 1'"):
            with self.subTest(command=command):
                self.assertFalse(perm.decide("Bash", {"command": command}, CFG))

    def test_no_sql_code_is_left(self):
        for name in ("sql_ok", "sql_tool_ok", "sql_tokens", "SQL_SAFE"):
            self.assertFalse(hasattr(perm, name), name)
        self.assertNotIn("sql", SCRIPT.read_text().lower())
        self.assertEqual(json.loads((PLUGIN / "hooks" / "hooks.json").read_text())["hooks"]["PreToolUse"][0]["matcher"], "Bash")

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
        for cfg in (None, "{", "[]", '{"commands": 5}'):
            with self.subTest(cfg=cfg):
                self.assertEqual(self.run_hook(call, self.project(cfg)), "")

    def test_an_old_sql_key_is_ignored_not_an_error(self):
        call = {"tool_name": "Bash", "tool_input": {"command": "git status"}}
        for cfg in ('{"sql": {"tools": []}}', '{"sql": 5}', '{"commands": [], "sql": {"role": "x"}}'):
            with self.subTest(cfg=cfg):
                out = json.loads(self.run_hook(call, self.project(cfg)))
                self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "allow")
        sql = {"tool_name": "mcp__db__run_sql", "tool_input": {"sql": "select 1"}}
        self.assertEqual(self.run_hook(sql, self.project(json.dumps(CFG))), "")


class Rules(unittest.TestCase):
    def test_rules_claude_is_gone(self):
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": "/nonexistent"}), \
                mock.patch("sys.stdin", io.StringIO("")), mock.patch("sys.stdout", out):
            self.assertEqual(perm.main(["permissions.py", "rules", "claude"]), 0)
        self.assertEqual(out.getvalue(), "")

    def test_codex_rules_skip_unparsable_commands(self):
        out = perm.rules({"commands": ["a | b", "npm run lint"]})
        self.assertNotIn("null", out)
        self.assertIn('prefix_rule(pattern=["npm", "run", "lint"], decision="allow")', out)
        self.assertNotIn('"a"', out)

    def test_codex_rules_are_prefix_rules(self):
        lines = perm.rules(CFG).splitlines()
        self.assertIn('prefix_rule(pattern=["git", "status"], decision="allow")', lines)
        self.assertIn('prefix_rule(pattern=["python3", "evals/run.py", "--check"], decision="allow")', lines)
        self.assertTrue(all(line.startswith("prefix_rule(") for line in lines))


if __name__ == "__main__":
    unittest.main()
