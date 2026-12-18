"""poll.sh STACK line: stack-config.py check at most once per stack_check_hours; board-edit keeps last_stack_check."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

import test_dispatcher_board as board

PLUGIN = board.PLUGIN
BOARD_EDIT = PLUGIN / "skills" / "dispatcher-board" / "scripts" / "board-edit.py"

# Fake stack-config.py: logs one line per call and prints the text in STACK_OUT.
FAKE = """import os, sys
with open(os.environ["STACK_LOG"], "a") as log:
    log.write("call\\n")
with open(os.environ["STACK_OUT"], encoding="utf-8", errors="replace") as f:
    sys.stdout.write(f.read())
"""


class StackCase(board.PollCase):
    def setUp(self):
        super().setUp()
        (self.dir / ".claude").mkdir()
        (self.dir / ".claude" / "stack.json").write_text("{}")
        self.fake = self.dir / "stack.py"
        self.fake.write_text(FAKE)
        self.out = self.dir / "out.txt"
        self.log = self.dir / "calls.txt"

    def check(self, text="ok\n", **extra):
        self.out.write_text(text)
        return self.poll(STACK_SCRIPT=str(self.fake), STACK_LOG=str(self.log), STACK_OUT=str(self.out), **extra)

    def stack_lines(self, lines):
        return [line for line in lines if line.startswith("STACK:")]

    def calls(self):
        return self.log.read_text().count("call\n") if self.log.exists() else 0

    def board_state(self, **keys):
        state = self.state()
        state.update(keys)
        self.set_state(state)


class StackLine(StackCase):
    def test_behind_prints_one_line_with_the_count(self):
        lines = self.check("behind 2 versions, 1 step waiting\n")
        self.assertEqual(self.stack_lines(lines), ["STACK:behind 2"])
        self.assertEqual(self.calls(), 1)

    def test_current_host_prints_nothing(self):
        self.assertEqual(self.stack_lines(self.check("ok\n")), [])
        self.assertEqual(self.calls(), 1)

    def test_a_second_run_inside_the_window_prints_nothing(self):
        self.assertEqual(self.stack_lines(self.check("behind 2 versions, none waiting\n")), ["STACK:behind 2"])
        self.board_state(last_stack_check=board.ago(1))  # what the dispatcher writes with board-edit set
        self.assertEqual(self.stack_lines(self.check("behind 2 versions, none waiting\n")), [])
        self.assertEqual(self.calls(), 1)

    def test_it_checks_again_after_the_window(self):
        self.board_state(last_stack_check=board.ago(25 * 60))
        self.assertEqual(self.stack_lines(self.check("behind 1 version, none waiting\n")), ["STACK:behind 1"])

    def test_stack_check_hours_comes_from_the_board_state(self):
        self.board_state(stack_check_hours=1, last_stack_check=board.ago(90))
        self.assertEqual(self.stack_lines(self.check("behind 1 version, none waiting\n")), ["STACK:behind 1"])
        self.board_state(stack_check_hours=1, last_stack_check=board.ago(30))
        self.assertEqual(self.stack_lines(self.check("behind 1 version, none waiting\n")), [])

    def test_zero_hours_is_clamped_to_one_hour(self):
        self.board_state(stack_check_hours=0, last_stack_check=board.ago(30))
        self.assertEqual(self.stack_lines(self.check("behind 1 version, none waiting\n")), [])

    def test_a_future_or_unreadable_last_stack_check_counts_as_never(self):
        for stamp in (board.ago(-120), "soon"):
            with self.subTest(stamp=stamp):
                self.board_state(last_stack_check=stamp)
                self.assertEqual(self.stack_lines(self.check("behind 1 version, none waiting\n")), ["STACK:behind 1"])

    def test_bad_stack_check_hours_is_a_state_error(self):
        self.board_state(stack_check_hours="x")
        lines = self.check("behind 1 version, none waiting\n")
        self.assertEqual(lines, ["ERR:no-state"])

    def test_absent_script_prints_nothing_and_runs_nothing(self):
        lines = self.poll(STACK_SCRIPT=str(self.dir / "missing.py"), STACK_LOG=str(self.log), STACK_OUT=str(self.out))
        self.assertEqual(self.stack_lines(lines), [])
        self.assertEqual(self.calls(), 0)

    def test_missing_stack_json_prints_nothing_and_runs_nothing(self):
        (self.dir / ".claude" / "stack.json").unlink()
        self.assertEqual(self.stack_lines(self.check("behind 1 version, none waiting\n")), [])
        self.assertEqual(self.calls(), 0)

    def test_hostile_output_is_cut_to_one_short_line(self):
        text = "behind 3 versions, 1 step waiting\x1b[2J" + "x" * 1_000_000 + "\nbehind 9 versions, none waiting\n"
        self.assertEqual(self.stack_lines(self.check(text)), ["STACK:behind 3"])

    def test_control_characters_before_behind_print_nothing(self):
        self.assertEqual(self.stack_lines(self.check("\x1b[31mbehind 3 versions, none waiting\n")), [])

    def test_a_count_too_long_to_be_a_real_stack_prints_nothing(self):
        self.assertEqual(self.stack_lines(self.check("behind 1234567 versions, none waiting\n")), [])

    def test_script_and_stack_path_never_echo_a_typed_value(self):
        lines = self.poll(STACK_SCRIPT=str(self.dir / "secret-token-123.py"), STACK_LOG=str(self.log), STACK_OUT=str(self.out))
        self.assertNotIn("secret-token-123", "\n".join(lines))


class BoardEditKeepsStackCheck(unittest.TestCase):
    def edit(self, state, spec):
        body = "Board\n\n<!-- board-state " + json.dumps(state) + " -->\n"
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "cfg.json").write_text(json.dumps({"repo": "example/app"}))
            (d / "spec.json").write_text(json.dumps(spec))
            (d / "cur.md").write_text(body)
            subprocess.run([sys.executable, str(BOARD_EDIT), str(d / "spec.json"), str(d / "cur.md"), str(d / "new.md")],
                           check=True, capture_output=True, text=True,
                           env={**os.environ, "DISPATCHER_CONFIG": str(d / "cfg.json")})
            new = (d / "new.md").read_text()
        return json.loads(re.search(r"<!-- board-state (.*) -->", new).group(1))

    def test_set_writes_last_stack_check(self):
        state = self.edit({"running": [], "known": [], "started_today": 0},
                          {"set": {"last_stack_check": "2026-12-16T00:00:00Z"}})
        self.assertEqual(state["last_stack_check"], "2026-12-16T00:00:00Z")

    def test_other_edits_keep_last_stack_check(self):
        state = self.edit({"running": [], "known": [], "started_today": 0, "last_stack_check": "2026-12-16T00:00:00Z"},
                          {"remove": [5], "known_add": [9]})
        self.assertEqual(state["last_stack_check"], "2026-12-16T00:00:00Z")
        self.assertEqual(state["known"], [9])


if __name__ == "__main__":
    unittest.main()
