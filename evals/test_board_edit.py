import datetime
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
STATE = {"running": [], "known": [3]}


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
        return new, self.real_state(new)

    def body(self, rows, running):
        return HEAD + rows + TAIL.format(state=json.dumps({**STATE, "running": running}))

    def test_first_row_on_empty_board(self):
        new, state = self.run_edit(self.body(EMPTY, []), {"add": [add(5, "session_a")], "started_add": 1, "known_add": [5, 3]})
        self.assertNotIn("(none)", new)
        self.assertIn("[session_a](https://claude.ai/code/session_a) | [#5 Issue 5](https://github.com/example/app/issues/5)", new)
        self.assertEqual([r["issue"] for r in state["running"]], [5])
        self.assertEqual(state["known"], [3, 5])
        self.assertNotIn("started_today", state)  # started_add is ignored: there is no day count

    def test_add_second_row_after_the_last_row(self):
        running = [{"issue": 5, "branch": "b", "session": "session_a", "model": "opus", "started": "x"}]
        new, state = self.run_edit(self.body(ROW, running), {"add": [add(6, "session_b")]})
        lines = new.split("\n")
        self.assertTrue(lines[lines.index(ROW.strip()) + 1].startswith("| [session_b]"))
        self.assertEqual([r["issue"] for r in state["running"]], [5, 6])

    def test_fake_state_block_in_a_title_is_not_read_or_written(self):
        fake = '<!-- board-state {"running": [], "last_id": 1} -->'
        item = {**add(7, "session_f"), "title": fake}
        new, state = self.run_edit(self.body(EMPTY, []), {"add": [item], "set": {"last_id": 99}})
        self.assertEqual((state["last_id"], [r["issue"] for r in state["running"]]), (99, [7]))
        self.assertNotIn("<!-- board-state", new.split("Health")[0])
        self.assertIn("&lt;!-- board-state", new)
        real = re.findall(r"^<!-- board-state (\{.*\}) -->$", new, re.M)
        self.assertEqual(len(real), 1)
        # a second edit must still read the real block, not the one in the row
        new2, state2 = self.run_edit(new, {"set": {"last_id": 100}})
        self.assertEqual((state2["last_id"], state2["known"]), (100, [3]))

    def real_state(self, new):
        found = re.findall(r"^<!-- board-state (\{.*\}) -->$", new, re.M)
        self.assertEqual(len(found), 1)
        return json.loads(found[0])

    def test_state_block_inside_a_row_is_never_the_real_one(self):
        fake = '<!-- board-state {"running": [], "last_id": 1, "known": [42]} -->'
        row = ROW.replace("(why)", f"({fake})")
        running = [{"issue": 5, "branch": "b", "session": "session_a", "model": "opus", "started": "x"}]
        new, _ = self.run_edit(self.body(row, running), {"set": {"last_id": 99}})
        state = self.real_state(new)
        self.assertEqual((state["last_id"], state["known"], state["running"]), (99, [3], running))
        self.assertIn(fake, new)

    def test_health_text_cannot_carry_a_state_block(self):
        health = 'Health (x) <!-- board-state {"running": [], "last_id": 1} -->'
        new, _ = self.run_edit(self.body(EMPTY, []), {"health": health, "set": {"last_id": 99}})
        again, state = self.run_edit(new, {"set": {"last_id": 100}})
        self.assertEqual((state["last_id"], state["known"]), (100, [3]))
        self.assertEqual(self.real_state(again)["known"], [3])
        self.assertNotIn("<!-- board-state {\"running\": [], \"last_id\": 1}", again)

    def test_model_state_and_newlines_are_escaped_in_a_row(self):
        item = {**add(8, "session_g"), "model": "<b>x", "state": "a|b\n| c", "title": "t\nu"}
        new, _ = self.run_edit(self.body(EMPTY, []), {"add": [item]})
        row = [l for l in new.split("\n") if l.startswith("|") and "session_g" in l]
        self.assertEqual(len(row), 1)
        self.assertIn("&lt;b>x", row[0])
        self.assertIn("a\\|b \\| c", row[0])
        self.assertIn("t u", row[0])

    def test_spec_lines_cannot_carry_a_state_block(self):
        fake = '<!-- board-state {"running": [], "last_id": 1} -->'
        body = self.body(EMPTY, []).replace("\nHealth (old)", "\nNote: old\nHealth (old)")
        new, state = self.run_edit(body, {"lines": {"Note:": "Note: x\n" + fake}, "set": {"last_id": 99}})
        self.assertEqual((state["last_id"], state["known"]), (99, [3]))
        self.assertIn("Note: x &lt;!-- board-state", new)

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

    def test_reviewed_sets_the_sha_on_the_running_entry(self):
        running = [{"issue": 5, "branch": "b", "session": "session_a", "model": "opus", "started": "x"}]
        _, state = self.run_edit(self.body(ROW, running), {"reviewed": {"5": "abc123"}})
        self.assertEqual(state["running"][0]["reviewed_sha"], "abc123")

    def test_started_add_is_ignored(self):
        body = HEAD + EMPTY + TAIL.format(state=json.dumps({**STATE, "day": "2000-01-01", "started_today": 4}))
        new, state = self.run_edit(body, {"started_add": 1, "known_add": [5]})
        self.assertEqual(state["known"], [3, 5])
        self.assertNotIn("started_add", new)
        self.assertNotIn("day", state)

    def test_edit_drops_the_day_count(self):
        today = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
        body = HEAD + EMPTY + TAIL.format(state=json.dumps({**STATE, "daily_cap": 10, "day": today, "started_today": 4}))
        new, state = self.run_edit(body, {"set": {"last_id": 7}})
        for key in ("day", "started_today", "daily_cap"):
            self.assertNotIn(key, state)
            self.assertNotIn(f'"{key}"', new)
        self.assertEqual(state["last_id"], 7)

    def test_prints_the_running_count_only(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "cfg.json").write_text(json.dumps({"repo": "example/app"}))
            (d / "spec.json").write_text(json.dumps({"add": [add(5, "session_a")]}))
            (d / "cur.md").write_text(self.body(EMPTY, []))
            done = subprocess.run([sys.executable, str(SCRIPT), d / "spec.json", d / "cur.md", d / "new.md"],
                                  check=True, capture_output=True, text=True,
                                  env={**os.environ, "DISPATCHER_CONFIG": str(d / "cfg.json")})
        self.assertEqual(done.stdout, "1 running\n")

    def test_held_and_queued_add_and_remove(self):
        body = HEAD + EMPTY + TAIL.format(state=json.dumps({**STATE, "held": [{"issue": 7, "deps": [3]}],
                                                            "queued": [{"issue": 8, "not_before": "2026-01-01T00:00:00Z"}]}))
        _, state = self.run_edit(body, {"held_add": [{"issue": 9, "not_before": "2026-02-01T00:00:00Z"}], "held_remove": [7],
                                        "queued_add": [{"issue": 8, "not_before": "2026-03-01T00:00:00Z"}]})
        self.assertEqual([h["issue"] for h in state["held"]], [9])
        self.assertEqual(state["queued"], [{"issue": 8, "not_before": "2026-03-01T00:00:00Z"}])

    def test_wait_add_replaces_by_issue_and_wait_remove_drops(self):
        old = {"issue": 7, "what": "old", "set": "2026-01-01T00:00:00Z", "due": "2026-01-02T00:00:00Z"}
        body = HEAD + EMPTY + TAIL.format(state=json.dumps({**STATE, "waits": [old]}))
        _, state = self.run_edit(body, {"wait_add": [
            {"issue": 7, "what": "validator", "due": "2026-02-01T00:00:00Z", "set": "2026-01-30T00:00:00Z"},
            {"issue": 8, "what": "child reply", "due": "2026-03-01T00:00:00Z"}]})
        self.assertEqual(state["waits"][0], {"issue": 7, "what": "validator", "set": "2026-01-30T00:00:00Z",
                                             "due": "2026-02-01T00:00:00Z"})
        self.assertEqual([w["issue"] for w in state["waits"]], [7, 8])
        self.assertRegex(state["waits"][1]["set"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
        _, state = self.run_edit(body, {"wait_remove": [7]})
        self.assertEqual(state["waits"], [])

    def test_bad_waits_are_refused_and_write_nothing(self):
        for spec in ({"wait_add": [{"issue": 7, "what": "x", "due": "2026-01-01"}]},
                     {"wait_add": [{"issue": 7, "what": " ", "due": "2026-01-01T00:00:00Z"}]},
                     {"wait_add": [{"issue": "7", "what": "x", "due": "2026-01-01T00:00:00Z"}]},
                     {"wait_add": [{"issue": 7, "what": "x", "due": "2026-01-01T00:00:00Z", "set": "soon"}]},
                     {"wait_remove": ["7"]}):
            with self.assertRaises(subprocess.CalledProcessError):
                self.run_edit(self.body(EMPTY, []), spec)

    def test_health_stamps_last_poll_and_other_edits_do_not(self):
        _, state = self.run_edit(self.body(EMPTY, []), {"set": {"last_id": 3}})
        self.assertNotIn("last_poll", state)
        _, state = self.run_edit(self.body(EMPTY, []), {"health": "Health (poll): ok"})
        self.assertRegex(state["last_poll"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")

    def test_settings_lines_set_their_state_keys_after_set(self):
        body = "MAX_SESSIONS: 5\nSTOP: no\nPOLL_MINUTES: 60\n" + self.body(EMPTY, [])
        _, state = self.run_edit(body, {"set": {"max": 9},
                                        "lines": {"MAX_SESSIONS:": "MAX_SESSIONS: 3", "STOP:": "STOP: yes",
                                                  "POLL_MINUTES:": "POLL_MINUTES: 30"}})
        self.assertEqual((state["max"], state["stop"], state["poll_minutes"]), (3, True, 30))

    def test_unreadable_settings_values_are_refused_and_write_nothing(self):
        body = "MAX_SESSIONS: 5\nSTOP: no\n" + self.body(EMPTY, [])
        for prefix, text in (("MAX_SESSIONS:", "MAX_SESSIONS: five"), ("MAX_SESSIONS:", "MAX_SESSIONS: 0"),
                             ("MAX_SESSIONS:", "MAX_SESSIONS:"), ("STOP:", "STOP: maybe")):
            with self.assertRaises(subprocess.CalledProcessError):
                self.run_edit(body, {"lines": {prefix: text}})

    def test_bad_hold_specs_are_refused_and_write_nothing(self):
        for spec in ({"held_add": [{"issue": 7, "not_before": "next week"}]},
                     {"queued_add": [{"issue": 8}]},
                     {"queued_add": [{"issue": 8, "not_before": "2026-03-01"}]},
                     {"held_add": [{"issue": 7, "deps": ["3"]}]},
                     {"held_add": [{"issue": "7"}]},
                     {"held_remove": ["7"]},
                     {"remove": ["7"]},
                     {"known_add": ["7"]}):
            with tempfile.TemporaryDirectory() as d:
                d = Path(d)
                (d / "cfg.json").write_text(json.dumps({"repo": "example/app"}))
                (d / "spec.json").write_text(json.dumps(spec))
                (d / "cur.md").write_text(self.body(EMPTY, []))
                result = subprocess.run([sys.executable, str(SCRIPT), d / "spec.json", d / "cur.md", d / "new.md"],
                                        env={**os.environ, "DISPATCHER_CONFIG": str(d / "cfg.json")},
                                        capture_output=True, text=True)
                self.assertNotEqual(result.returncode, 0, spec)
                self.assertFalse((d / "new.md").exists(), spec)

    def test_string_deps_and_unreadable_refs_are_kept(self):
        body = self.body(EMPTY, [])
        new, state = self.run_edit(body, {"held_add": [{"issue": 9, "not_before": "2026-02-01T00:00:00Z", "deps": [3, "other/lib#5"]}],
                                          "set": {"unreadable": ["9:other/lib#5"]}})
        self.assertEqual(state["held"][0]["deps"], [3, "other/lib#5"])
        self.assertEqual(state["unreadable"], ["9:other/lib#5"])
        _, state = self.run_edit(new, {"set": {"last_id": 5}})
        self.assertEqual(state["unreadable"], ["9:other/lib#5"])
        self.assertEqual(state["held"][0]["deps"], [3, "other/lib#5"])

    def test_bad_cross_repo_shapes_are_refused_and_write_nothing(self):
        for spec in ({"held_add": [{"issue": 7, "deps": ["../x#1"]}]},
                     {"held_add": [{"issue": 7, "deps": ["o/r#0"]}]},
                     {"held_add": [{"issue": 7, "deps": ["o/r#12345678"]}]},
                     {"held_add": [{"issue": 7, "deps": ["o/r"]}]},
                     {"held_add": [{"issue": 7, "deps": [True]}]},
                     {"held_add": [{"issue": 7, "deps": [{"repo": "o/r"}]}]},
                     {"set": {"unreadable": "31:o/r#5"}},
                     {"set": {"unreadable": ["31:o/r"]}},
                     {"set": {"unreadable": ["x:o/r#5"]}},
                     {"set": {"unreadable": ["31:../x#1"]}},
                     {"set": {"unreadable": ["31:o/r#5"] * 201}}):
            with tempfile.TemporaryDirectory() as d:
                d = Path(d)
                (d / "cfg.json").write_text(json.dumps({"repo": "example/app"}))
                (d / "spec.json").write_text(json.dumps(spec))
                (d / "cur.md").write_text(self.body(EMPTY, []))
                result = subprocess.run([sys.executable, str(SCRIPT), d / "spec.json", d / "cur.md", d / "new.md"],
                                        env={**os.environ, "DISPATCHER_CONFIG": str(d / "cfg.json")},
                                        capture_output=True, text=True)
                self.assertNotEqual(result.returncode, 0, spec)
                self.assertFalse((d / "new.md").exists(), spec)

    def test_notify_config_value_is_checked(self):
        new, _ = self.run_edit(self.body(EMPTY, []), {}, {"repo": "example/app", "notify": "workflow"})
        self.assertIn("board-state", new)
        with self.assertRaises(subprocess.CalledProcessError) as e:
            self.run_edit(self.body(EMPTY, []), {}, {"repo": "example/app", "notify": "telegram"})
        self.assertIn("ERR:config notify", e.exception.stderr)

    def test_handover_tokens_is_a_known_key(self):
        new, _ = self.run_edit(self.body(EMPTY, []), {}, {"repo": "example/app", "handoverTokens": 400000})
        self.assertIn("board-state", new)

    def test_unknown_or_allow_config_keys_are_refused(self):
        for cfg in ({"repo": "example/app", "surprise": 1},
                    {"repo": "example/app", "deploy": {"allowAnything": True}},
                    {"repo": "example/app", "reply": [{"AllowList": []}]},
                    {"repo": "example/app", "deploy": {"bogus": 1}}):
            with self.assertRaises(subprocess.CalledProcessError) as e:
                self.run_edit(self.body(EMPTY, []), {}, cfg)
            self.assertIn("unknown config key", e.exception.stderr)

    def raw(self, extra, rows=EMPTY):
        return HEAD + rows + TAIL.format(state=json.dumps({**STATE, **extra}))

    def test_finished_removes_the_row_and_records_it(self):
        running = [{"issue": 5, "branch": "b", "session": "session_a", "model": "opus", "started": "x"}]
        new, state = self.run_edit(self.body(ROW, running), {"finished": [5]})
        self.assertNotIn("session_a", new)
        self.assertEqual((state["running"], state["finished"]), ([], [5]))

    def test_a_finish_after_a_digest_is_queued_for_the_next_one(self):
        _, state = self.run_edit(self.raw({"finished": []}), {"finished": [5]})
        self.assertEqual(state["finished"], [5])
        self.assertNotIn("reported", state)

    def test_reported_add_drops_digested_items_and_sets_last_digest(self):
        _, state = self.run_edit(self.raw({"finished": [5, 6], "reported": [9]}), {"reported_add": [5]})
        self.assertEqual(state["finished"], [6])
        self.assertNotIn("reported", state)
        self.assertRegex(state["last_digest"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")

    def test_minutes_settings_are_whole_numbers_of_at_least_one(self):
        _, state = self.run_edit(self.body(EMPTY, []), {"set": {"stuck_minutes": 10, "digest_minutes": 5}})
        self.assertEqual((state["stuck_minutes"], state["digest_minutes"]), (10, 5))
        for bad in (0, "soon", 2.5, True):
            with self.assertRaises(subprocess.CalledProcessError):
                self.run_edit(self.body(EMPTY, []), {"set": {"stuck_minutes": bad}})

    def test_finished_and_reported_take_integers_only(self):
        for spec in ({"finished": ["5"]}, {"reported_add": [True]}):
            with self.assertRaises(subprocess.CalledProcessError):
                self.run_edit(self.body(EMPTY, []), spec)

    def test_refusals_do_not_echo_the_typed_value(self):
        with self.assertRaises(subprocess.CalledProcessError) as e:
            self.run_edit(self.body(EMPTY, []), {"held_add": [{"issue": 7, "not_before": "next week"}]})
        self.assertNotIn("next week", e.exception.stderr)

    def needs_run(self, body, spec):
        """(new body, state, stdout) of one edit, so the NEEDS:send line can be read."""
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "cfg.json").write_text(json.dumps({"repo": "example/app"}))
            (d / "spec.json").write_text(json.dumps(spec))
            (d / "cur.md").write_text(body)
            out = subprocess.run([sys.executable, str(SCRIPT), d / "spec.json", d / "cur.md", d / "new.md"], check=True,
                                 env={**os.environ, "DISPATCHER_CONFIG": str(d / "cfg.json")}, capture_output=True, text=True).stdout
            new = (d / "new.md").read_text()
        return new, self.real_state(new), out

    def test_needs_sends_on_a_new_day(self):
        body = "## Needs you\n\n- Issue 44: delete exports?\n\n" + self.raw({"needs_day": "2000-01-01"})
        new, state, out = self.needs_run(body, {"needs": ["Issue 44: delete exports?"]})
        self.assertEqual(out.split()[-1], "NEEDS:send")
        self.assertEqual(state["needs_day"], datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d"))
        self.assertIn("## Needs you\n\n- Issue 44: delete exports?\n\n## Running now", new)

    def test_needs_does_not_send_again_for_the_same_lines_that_day(self):
        new, _, first = self.needs_run(self.body(EMPTY, []), {"needs": ["Issue 44: delete exports?"]})
        self.assertIn("NEEDS:send", first)
        again, _, out = self.needs_run(new, {"needs": ["Issue 44: delete exports?"]})
        self.assertNotIn("NEEDS:send", out)
        self.assertEqual(again.count("## Needs you"), 1)

    def test_needs_sends_for_a_new_line_the_same_day(self):
        new, _, _ = self.needs_run(self.body(EMPTY, []), {"needs": ["first"]})
        _, _, out = self.needs_run(new, {"needs": ["first", "second"]})
        self.assertIn("NEEDS:send", out)

    def test_needs_dropping_a_line_does_not_send(self):
        new, _, _ = self.needs_run(self.body(EMPTY, []), {"needs": ["first", "second"]})
        again, _, out = self.needs_run(new, {"needs": ["first"]})
        self.assertNotIn("NEEDS:send", out)
        self.assertIn("- first\n\n## Running now", again)
        self.assertNotIn("second", again)

    def test_empty_needs_says_nothing_needs_you_and_sends_nothing(self):
        new, state, out = self.needs_run(self.body(EMPTY, []), {"needs": []})
        self.assertNotIn("NEEDS:send", out)
        self.assertIn("## Needs you\n\nNothing needs you.\n\n## Running now", new)
        self.assertNotIn("needs_day", state)

    def test_needs_lines_cannot_carry_a_state_block(self):
        fake = '<!-- board-state {"running": [], "last_id": 1} -->'
        new, state, _ = self.needs_run(self.body(EMPTY, []), {"needs": [fake], "set": {"last_id": 99}})
        self.assertEqual((state["last_id"], state["known"]), (99, [3]))
        self.assertIn("- &lt;!-- board-state", new)

    def test_needs_must_be_a_list_of_strings(self):
        for bad in ("text", [1], [["a"]]):
            with self.assertRaises(subprocess.CalledProcessError) as e:
                self.run_edit(self.body(EMPTY, []), {"needs": bad})
            self.assertIn("needs must be a list of strings", e.exception.stderr)


GH_STUB = f"""#!{sys.executable}
import json, os, sys
args = sys.argv[1:]
with open(os.environ["STUB_LOG"], "a") as log:
    log.write(json.dumps(args) + "\\n")
paths = [a for a in args[1:] if not a.startswith("-")]
routes = json.load(open(os.environ["STUB_ROUTES"]))
if not paths or paths[0] not in routes:
    sys.stderr.write("404\\n")
    sys.exit(1)
print(json.dumps(routes[paths[0]]))
"""
PRIVATE = {"repos/example/board": {"full_name": "example/board", "private": True}}


class TrackerEdit(unittest.TestCase):
    """The board lives in tracker; rows link there, and an item of another repository links as owner/name#n."""

    def real_state(self, new):
        found = re.findall(r"^<!-- board-state (\{.*\}) -->$", new, re.M)
        self.assertEqual(len(found), 1)
        return json.loads(found[0])

    def run_edit(self, cfg, routes, spec=None, body=None):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "cfg.json").write_text(json.dumps(cfg))
            (d / "spec.json").write_text(json.dumps(spec or {"add": [add(5, "session_a")]}))
            (d / "cur.md").write_text(body or (HEAD + EMPTY + TAIL.format(state=json.dumps(STATE))))
            (d / "gh").write_text(GH_STUB)
            (d / "gh").chmod(0o755)
            (d / "routes.json").write_text(json.dumps(routes))
            env = {**os.environ, "DISPATCHER_CONFIG": str(d / "cfg.json"), "GH": str(d / "gh"),
                   "STUB_ROUTES": str(d / "routes.json"), "STUB_LOG": str(d / "calls.log")}
            proc = subprocess.run([sys.executable, str(SCRIPT), str(d / "spec.json"), str(d / "cur.md"), str(d / "new.md")],
                                  env=env, capture_output=True, text=True, check=False)
            new = (d / "new.md").read_text() if (d / "new.md").exists() else None
            calls = (d / "calls.log").read_text() if (d / "calls.log").exists() else ""
        return proc, new, calls

    def test_rows_link_into_the_tracker(self):
        proc, new, _ = self.run_edit({"repo": "example/app", "tracker": "example/board"}, PRIVATE)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("[#5 Issue 5](https://github.com/example/board/issues/5)", new)
        self.assertNotIn("example/app/issues/5", new)

    def test_an_item_of_another_repository_links_as_owner_name_hash(self):
        item = {**add(5, "session_a"), "repo": "example/other"}
        proc, new, _ = self.run_edit({"repo": "example/app", "tracker": "example/board"}, PRIVATE, {"add": [item]})
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("[example/other#5 Issue 5](https://github.com/example/other/issues/5)", new)
        self.assertEqual(self.real_state(new)["running"][0]["repo"], "example/other")
        removed = self.run_edit({"repo": "example/app", "tracker": "example/board"}, PRIVATE, {"remove": [5]}, new)[1]
        self.assertNotIn("example/other#5", removed)
        self.assertNotIn("session_a", removed.split("<!--")[0])

    def test_a_repository_equal_to_the_tracker_keeps_the_plain_link(self):
        item = {**add(5, "session_a"), "repo": "example/board"}
        proc, new, _ = self.run_edit({"repo": "example/app", "tracker": "example/board"}, PRIVATE, {"add": [item]})
        self.assertIn("[#5 Issue 5](https://github.com/example/board/issues/5)", new)
        self.assertNotIn("repo", self.real_state(new)["running"][0])

    def test_a_public_tracker_is_refused_and_writes_nothing(self):
        routes = {"repos/example/board": {"full_name": "example/board", "private": False}}
        proc, new, _ = self.run_edit({"repo": "example/app", "tracker": "example/board"}, routes)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("ERR:public-tracker", proc.stderr)
        self.assertIsNone(new)

    def test_a_tracker_read_without_private_true_is_refused_and_writes_nothing(self):
        for value in (None, "true", 1, "missing"):
            info = {"full_name": "example/board"}
            if value != "missing":
                info["private"] = value
            proc, new, _ = self.run_edit({"repo": "example/app", "tracker": "example/board"}, {"repos/example/board": info})
            self.assertNotEqual(proc.returncode, 0, value)
            self.assertIn("ERR:public-tracker", proc.stderr, value)
            self.assertIsNone(new, value)

    def test_a_failed_tracker_read_is_refused_and_writes_nothing(self):
        proc, new, _ = self.run_edit({"repo": "example/app", "tracker": "example/board"}, {})
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("ERR:gh tracker", proc.stderr)
        self.assertIsNone(new)

    def test_a_tracker_equal_to_the_repo_must_be_private_too(self):
        routes = {"repos/example/app": {"full_name": "example/app", "private": False}}
        proc, new, _ = self.run_edit({"repo": "example/app", "tracker": "example/app"}, routes)
        self.assertIn("ERR:public-tracker", proc.stderr)
        self.assertIsNone(new)

    def test_no_tracker_key_reads_nothing_and_links_to_the_repo(self):
        proc, new, calls = self.run_edit({"repo": "example/app"}, {})
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("[#5 Issue 5](https://github.com/example/app/issues/5)", new)
        self.assertEqual(calls, "")

    def test_a_tracker_name_must_be_owner_name(self):
        for bad in ("../x", "bad", 7):
            proc, new, _ = self.run_edit({"repo": "example/app", "tracker": bad}, PRIVATE)
            self.assertIn("ERR:config tracker", proc.stderr, bad)
            self.assertIsNone(new)

    def test_a_bad_repo_on_an_item_is_refused(self):
        proc, new, _ = self.run_edit({"repo": "example/app"}, {}, {"add": [{**add(5, "s"), "repo": "../x"}]})
        self.assertNotEqual(proc.returncode, 0)
        self.assertIsNone(new)


if __name__ == "__main__":
    unittest.main()
