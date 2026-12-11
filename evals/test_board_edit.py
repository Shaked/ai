import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "plugins/dispatcher-board/skills/dispatcher-board/scripts/board-edit.py"
HEAD = "## Running now\n\n| Session | Work | Model | State |\n| - | - | - | - |\n"
EMPTY = "| (none) | Nothing running | - | - |\n"
ROW = "| [session_a](https://claude.ai/code/session_a) | [#5 Five](https://github.com/example/app/issues/5) (why) | Opus | working |\n"
TAIL = "\nHealth (old)\n\n<!-- board-state {state} -->\n"
STATE = {"running": [], "known": [3], "started_today": 0}


def add(issue, session):
    return {"session": session, "issue": issue, "title": f"Issue {issue}", "why": "first",
            "model": "Sonnet", "state": "starting", "branch": f"task-{issue}", "started": "2026-01-01T00:00:00Z"}


class BoardEditTest(unittest.TestCase):
    def run_edit(self, body, spec, cfg=None):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "cfg.json").write_text(json.dumps(cfg or {"repo": "example/app"}))
            (d / "spec.json").write_text(json.dumps(spec))
            (d / "cur.md").write_text(body)
            env = {**os.environ, "DISPATCHER_CONFIG": str(d / "cfg.json")}
            subprocess.run([sys.executable, str(SCRIPT), d / "spec.json", d / "cur.md", d / "new.md"],
                           check=True, env=env, capture_output=True, text=True)
            new = (d / "new.md").read_text()
        state = json.loads(re.search(r"<!-- board-state (\{.*?\}) -->", new, re.S).group(1))
        return new, state

    def body(self, rows, running):
        return HEAD + rows + TAIL.format(state=json.dumps({**STATE, "running": running}))

    def test_first_row_on_empty_board(self):
        new, state = self.run_edit(self.body(EMPTY, []), {"add": [add(5, "session_a")], "started_add": 1, "known_add": [5, 3]})
        self.assertNotIn("(none)", new)
        self.assertIn("[session_a](https://claude.ai/code/session_a) | [#5 Issue 5](https://github.com/example/app/issues/5)", new)
        self.assertEqual([r["issue"] for r in state["running"]], [5])
        self.assertEqual((state["started_today"], state["known"]), (1, [3, 5]))

    def test_add_second_row_after_the_last_row(self):
        running = [{"issue": 5, "branch": "b", "session": "session_a", "model": "opus", "started": "x"}]
        new, state = self.run_edit(self.body(ROW, running), {"add": [add(6, "session_b")]})
        lines = new.split("\n")
        self.assertTrue(lines[lines.index(ROW.strip()) + 1].startswith("| [session_b]"))
        self.assertEqual([r["issue"] for r in state["running"]], [5, 6])

    def test_remove_last_row_restores_the_empty_row(self):
        running = [{"issue": 5, "branch": "b", "session": "session_a", "model": "opus", "started": "x"}]
        new, state = self.run_edit(self.body(ROW, running), {"remove": [5], "health": "Health (new)"})
        self.assertIn(EMPTY.strip(), new)
        self.assertNotIn("session_a", new.split("<!--")[0])
        self.assertIn("Health (new)", new)
        self.assertEqual(state["running"], [])

    def test_replacement_for_the_same_issue_stays_in_state(self):
        running = [{"issue": 5, "branch": "b", "session": "session_a", "model": "opus", "started": "x"}]
        new, state = self.run_edit(self.body(ROW, running), {"remove": [5], "add": [add(5, "session_c")]})
        self.assertEqual([r["session"] for r in state["running"]], ["session_c"])
        self.assertIn("session_c", new)
        self.assertNotIn("session_a", new.split("<!--")[0])

    def test_set_and_lines_update_cursor_and_settings(self):
        body = "MAX_SESSIONS: 5\n" + self.body(EMPTY, [])
        new, state = self.run_edit(body, {"set": {"last_id": 77}, "lines": {"MAX_SESSIONS:": "MAX_SESSIONS: 3"}})
        self.assertEqual(state["last_id"], 77)
        self.assertTrue(new.startswith("MAX_SESSIONS: 3\n"))

    def test_state_update_and_valid_json(self):
        running = [{"issue": 5, "branch": "b", "session": "session_a", "model": "opus", "started": "x"}]
        new, state = self.run_edit(self.body(ROW, running), {"state": {"5": "PR open"}})
        self.assertIn("| Opus | PR open |", new)
        self.assertEqual(state["running"][0]["issue"], 5)

    def test_lines_replace_only_the_first_match_and_skip_rows_and_state(self):
        body = "MAX_SESSIONS: 5\nMAX_SESSIONS: 9\n" + self.body(EMPTY, [])
        new, state = self.run_edit(body, {"lines": {"MAX_SESSIONS:": "MAX_SESSIONS: 3", "|": "x", "<!--": "y"}})
        self.assertTrue(new.startswith("MAX_SESSIONS: 3\nMAX_SESSIONS: 9\n"))
        self.assertIn(EMPTY.strip(), new)
        self.assertEqual(state["known"], [3])

    def test_state_cell_escapes_pipes(self):
        running = [{"issue": 5, "branch": "b", "session": "session_a", "model": "opus", "started": "x"}]
        new, _ = self.run_edit(self.body(ROW, running), {"state": {"5": "PR a | b"}})
        self.assertIn("| Opus | PR a \\| b |", new)

    def test_unknown_or_allow_config_keys_are_refused(self):
        for cfg in ({"repo": "example/app", "surprise": 1},
                    {"repo": "example/app", "deploy": {"allowAnything": True}},
                    {"repo": "example/app", "reply": [{"AllowList": []}]}):
            with self.assertRaises(subprocess.CalledProcessError) as e:
                self.run_edit(self.body(EMPTY, []), {}, cfg)
            self.assertIn("unknown config key", e.exception.stderr)


if __name__ == "__main__":
    unittest.main()
