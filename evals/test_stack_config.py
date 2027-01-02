import argparse
import contextlib
import datetime
import importlib.util
import io
import json
import os
import shlex
import shutil
from pathlib import Path
import subprocess
import sys
import re
import tempfile
import unittest
from unittest import mock
import urllib.parse
import zipfile

import test_pointers
import test_skill_budget
import test_words_budget

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins/shaked-stack"
SCRIPT = PLUGIN / "skills/setup/scripts/stack-config.py"
POLICY = ("Claude never connects to or queries a project database (no SQL or database connector tool, no database client, "
          "no connection string). A database read or write is a checked-in script that runs in CI/CD or a job, and Claude reads "
          "that run's output. Tests on an in-memory or embedded database are not database access.")
DENY = ["mcp__Neon", "mcp__claude_ai_Neon", "Bash(psql *)", "Bash(pg_dump *)", "Bash(pg_restore *)", "Bash(pgcli *)",
        "Bash(mysql *)", "Bash(neonctl *)", "Bash(fly postgres *)", "Bash(flyctl postgres *)"]


def run(*args, env=None, cwd=None):
    try:
        p = subprocess.run([sys.executable, "-I", str(SCRIPT), *args], capture_output=True, text=True, env=env, cwd=cwd, timeout=30)
    except subprocess.TimeoutExpired:
        raise AssertionError("stack-config did not finish within 30 seconds") from None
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
        self.assertIn("ERR:config unknown key", run("check", "--path", self.path)[1])
        self.edit(lambda c: (c.pop("extra"), c["telegram"].update(AllowAll=True)))
        code, out = run("check", "--path", self.path)
        self.assertNotEqual(code, 0)
        self.assertIn("ERR:config allow key", out)

    def test_reply_section_is_optional_and_checked(self):
        self.init()
        self.edit(lambda c: c.update(reply={"max_words": 80}))
        self.assertEqual(run("check", "--path", self.path)[0], 0)
        self.edit(lambda c: c.update(reply={"max_lines": 0}))
        self.assertIn("ERR:config reply", run("check", "--path", self.path)[1])
        self.edit(lambda c: c.update(reply={"max_words": True}))
        self.assertIn("ERR:config reply", run("check", "--path", self.path)[1])
        self.edit(lambda c: c.update(reply={"max_words": 500}))
        self.assertIn("ERR:config reply", run("check", "--path", self.path)[1])
        self.edit(lambda c: c.update(reply={"hook": False, "max_lines": 2}))
        self.assertEqual(run("check", "--path", self.path)[0], 0)
        self.edit(lambda c: c.update(reply={"hook": 0}))
        self.assertIn("ERR:config reply", run("check", "--path", self.path)[1])

    def test_check_refuses_missing_tier_and_bad_value(self):
        self.init()
        self.edit(lambda c: c["roles"]["poll"].update(tier="nope"))
        self.assertIn("ERR:config roles.poll->nope", run("check", "--path", self.path)[1])
        self.edit(lambda c: c["roles"]["poll"].update(tier="bad value!"))
        self.assertIn("ERR:config roles.poll", run("check", "--path", self.path)[1])

    def test_check_refuses_unknown_effort_and_missing_effort(self):
        self.init()
        self.edit(lambda c: c["roles"]["child"].update(effort="turbo"))
        self.check_err("ERR:config roles.child.effort")
        self.edit(lambda c: c["roles"]["child"].pop("effort"))
        self.check_err("ERR:config roles.child.effort missing")
        for level in ("low", "medium", "high", "xhigh", "max"):
            self.init_again()
            self.edit(lambda c: c["roles"]["poll"].update(effort=level))
            self.assertEqual(run("check", "--path", self.path), (0, "ok\n"))

    def test_misspelled_role_key_is_refused(self):
        self.init()
        self.edit(lambda c: c["roles"]["child"].update(fallbak=c["roles"]["child"].pop("fallback")))
        self.check_err("ERR:config roles.child.fallbak")
        self.assertNotEqual(run("render-rule", "--path", self.path)[0], 0)

    def test_control_characters_in_errors_are_replaced(self):
        self.init()
        self.edit(lambda c: c["roles"].update({"x\r\x1b[2Jy": "small"}))
        code, out = run("check", "--path", self.path)
        self.assertNotEqual(code, 0)
        self.assertNotIn("\r", out)
        self.assertNotIn("\x1b", out)

    def test_fallback_must_name_an_existing_tier(self):
        self.init()
        self.edit(lambda c: c["roles"]["child"].update(fallback="nope"))
        self.check_err("ERR:config roles.child->nope")
        self.edit(lambda c: c["roles"]["child"].update(fallback=["medium"]))
        self.check_err("ERR:config roles.child.fallback")

    def test_legacy_string_roles_refused(self):
        self.init()
        self.edit(lambda c: c["roles"].update(poll="small"))
        self.check_err("ERR:config roles.poll")
        self.assertNotEqual(run("render-rule", "--path", self.path)[0], 0)

    def test_render_sorted_and_stable(self):
        self.init()
        code, out = run("render-rule", "--path", self.path)
        self.assertEqual(code, 0)
        self.assertIn("Claude Code", out.splitlines()[0])
        lines = [l for l in out.splitlines() if ": " in l and not l.startswith(("#", "Skills", "If a stack member"))]
        self.assertEqual(lines, [
            "child: haiku, effort high. After the same step fails twice: sonnet, same effort.",
            "consult: opus, effort high.",
            "design: fable, effort high.",
            "planner: opus, effort high.",
            "poll: haiku, effort low.",
            "validator: opus, effort high.",
        ])
        self.assertEqual(run("render-rule", "--path", self.path), (0, out))

    def test_rule_routes_doubts_to_consult_and_names_the_fallback(self):
        self.init()
        out = run("render-rule", "--path", self.path)[1]
        self.assertIn("A doubt goes to consult, never to the owner", out)
        self.assertIn("After the same step fails twice", out)
        self.assertIn("outside skill sets", out)

    def test_rule_carries_the_database_policy_for_both_runtimes(self):
        self.init()
        for extra in ([], ["--runtime", "codex"]):
            with self.subTest(extra=extra):
                out = run("render-rule", "--path", self.path, *extra)[1]
                self.assertIn(POLICY, out)

    def test_codex_runtime(self):
        self.init()
        code, out = run("render-rule", "--path", self.path, "--runtime", "codex")
        self.assertEqual(code, 0)
        self.assertIn("Codex", out.splitlines()[0])
        for line in ("child: Luna, effort high. After the same step fails twice: Terra, same effort.",
                     "consult: Sol, effort high.", "design: Sol, effort high.",
                     "poll: Luna, effort low.", "validator: Sol, effort high."):
            self.assertIn(line, out)
        self.assertNotIn("fable", out)
        self.assertNotIn("inherit-parent", out)
        self.assertNotIn("UNVERIFIED", out)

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

    def check_err(self, expect):
        code, out = run("check", "--path", self.path)
        self.assertNotEqual(code, 0)
        self.assertIn(expect, out)
        return out

    def test_telegram_off_by_default_and_only_enabled_key(self):
        self.init()
        self.assertEqual(json.loads(Path(self.path).read_text())["telegram"], {"enabled": False})

    def test_telegram_on_only_when_asked_and_no_names_written(self):
        run("init", "--path", self.path, "--repo", "o/r", "--telegram")
        self.assertEqual(json.loads(Path(self.path).read_text())["telegram"], {"enabled": True})
        text = Path(self.path).read_text()
        self.assertNotIn("Env", text)
        self.assertNotIn("TELEGRAM", text)

    def test_telegram_section_refuses_secret_shapes_and_bad_type(self):
        self.init()
        chat = -int("100" + "1" * 10)
        for bad in ("123456789:" + "a" * 30, "sk" + "-" + "a" * 24, chat, ["x", {"y": chat}]):
            with self.subTest(bad=str(bad)[:6]):
                self.edit(lambda c: c.update(telegram={"enabled": False, "token": bad}))
                self.check_err("ERR:config id-shaped value")
        self.edit(lambda c: c.update(telegram={"enabled": "yes"}))
        self.check_err("ERR:config telegram")

    def test_model_id_shaped_values_refused(self):
        self.init()
        for bad in ("123456789:" + "a" * 30, "cl" + "aude-opus-5", "g" + "pt-4o", "sk-" + "a" * 24, "-100" + "1" * 10):
            with self.subTest(bad=bad):
                self.init_again()
                self.edit(lambda c: c["tiers"]["high"].update(claude=bad))
                self.check_err("ERR:config tiers.high.claude")
                self.assertNotEqual(run("render-rule", "--path", self.path)[0], 0)

    def test_tier_needs_both_runtimes(self):
        for gone in ("claude", "codex"):
            with self.subTest(gone=gone):
                self.init_again()
                self.edit(lambda c: c["tiers"]["small"].pop(gone))
                self.check_err(f"ERR:config tiers.small.{gone} missing")

    def test_check_errors_go_to_stderr_and_exit_nonzero(self):
        self.init()
        self.edit(lambda c: c.update(extra=1))
        p = subprocess.run([sys.executable, "-I", str(SCRIPT), "check", "--path", self.path],
                           capture_output=True, text=True)
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(p.stdout, "")
        self.assertIn("ERR:config unknown key", p.stderr)

    def test_text_keys_must_be_strings(self):
        for key in ("repo", "ownerLogin", "ownerName", "footer"):
            for bad in (5, None, ["a"], {"a": 1}):
                with self.subTest(key=key, bad=bad):
                    self.init_again()
                    self.edit(lambda c: c.update({key: bad}))
                    self.check_err(f"ERR:config {key} type")

    def test_unreadable_files_give_one_line_no_traceback(self):
        self.init()
        deep = ("[" * 100000 + "]" * 100000).encode()
        for data in (b"\xff\xfe\x00\x80binary", b"{not json", b"", deep, b"[]", b"5", b'"x"', b"null"):
            Path(self.path).write_bytes(data)
            for cmd in ("check", "render-rule"):
                code, out = run(cmd, "--path", self.path)
                self.assertNotEqual(code, 0)
                self.assertEqual(out, "ERR:config unreadable\n")
            code, out = self.init()
            self.assertNotEqual(code, 0)
            self.assertNotIn("Traceback", out)
            self.assertTrue(out.startswith("ERR:exists"))
            self.assertEqual(Path(self.path).read_bytes(), data)
        code, out = run("check", "--path", self.dir.name)
        self.assertEqual((code != 0, out), (True, "ERR:config unreadable\n"))

    def test_deep_nesting_is_one_line_on_every_python(self):
        self.init()
        head, tail = '{"telegram": {"enabled": false, "x": ', "}}"
        for depth in (1000, 5000, 100000):
            Path(self.path).write_text(head + "[" * depth + "]" * depth + tail)
            for cmd in ("check", "render-rule"):
                with self.subTest(depth=depth, cmd=cmd):
                    self.assertEqual(run(cmd, "--path", self.path), (1, "ERR:config unreadable\n"))

    def test_walk_recursion_error_makes_the_file_unreadable(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("stack_config_under_test", SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.init()
        cfg = json.loads(Path(self.path).read_text())
        cfg["telegram"]["x"] = json.loads("[" * 200 + "]" * 200)
        Path(self.path).write_text(json.dumps(cfg))
        old = sys.getrecursionlimit()
        sys.setrecursionlimit(120)
        try:
            self.assertIsNone(mod.load(self.path, quiet=True))
        finally:
            sys.setrecursionlimit(old)
        self.assertIsNotNone(mod.load(self.path, quiet=True))

    def test_bom_file_is_accepted(self):
        self.init()
        Path(self.path).write_bytes(b"\xef\xbb\xbf" + Path(self.path).read_bytes())
        self.assertEqual(run("check", "--path", self.path), (0, "ok\n"))

    def test_secret_shapes_refused_in_every_string_case_blind(self):
        for key in ("footer", "ownerName", "repo"):
            for bad in ("123456789:" + "a" * 30, "Cl" + "aude-Opus-4", "G" + "PT-4"):
                with self.subTest(key=key, bad=bad[:5]):
                    self.init_again()
                    self.edit(lambda c: c.update({key: bad}))
                    self.check_err("ERR:config id-shaped value")

    def test_redaction_runs_before_truncation(self):
        token = "123456789:" + "a" * 30
        self.init()
        self.edit(lambda c: c["roles"].update({"x" * 24 + token: "small"}))
        out = self.check_err("ERR:config")
        self.assertNotIn("aaaa", out)
        self.assertIn("ERR:config redacted", out)

    def test_long_error_lines_are_cut_at_80(self):
        self.init()
        self.edit(lambda c: c["roles"].update({"x" * 200: "small"}))
        out = self.check_err("ERR:config roles.")
        self.assertEqual(len(out.rstrip("\n")), 80)

    def test_id_shaped_keys_are_refused(self):
        for where in ("tier", "telegram", "top"):
            with self.subTest(where=where):
                self.init_again()
                key = "sk" + "-" + "a" * 30
                if where == "tier":
                    self.edit(lambda c: c["tiers"].update({key: {"claude": "x", "codex": "y"}}))
                elif where == "telegram":
                    self.edit(lambda c: c["telegram"].update({key: 1}))
                else:
                    self.edit(lambda c: c.update({key: 1}))
                code, out = run("check", "--path", self.path)
                self.assertNotEqual(code, 0)
                self.assertNotIn("aaaa", out)

    def test_check_never_echoes_key_names(self):
        token = "123456789:" + "a" * 30
        for key in (token, "Allow" + token):
            with self.subTest(key=key[:6]):
                self.init_again()
                self.edit(lambda c: c.update({key: 1}))
                out = self.check_err("ERR:config")
                self.assertNotIn("aaaa", out)
        self.init_again()
        self.edit(lambda c: c["roles"].update({token: "small"}))
        self.assertNotIn("aaaa", self.check_err("ERR:config"))

    def test_stack_entry_points_allow_implicit_invocation(self):
        for plugin, name in (("shaked-stack", "clean-docs"), ("layers", "useful-tests"), ("ai-cleanup", "ai-cleanup")):
            base = PLUGIN.parent / plugin
            for host in (".claude-plugin", ".codex-plugin"):
                with self.subTest(host=host, plugin=plugin, skill=name):
                    manifest = json.loads((base / host / "plugin.json").read_text())
                    folder = base / manifest.get("skills", "skills") / name
                    text = (folder / "SKILL.md").read_text()
                    self.assertTrue(test_skill_budget.description(text))
                    self.assertNotRegex(text.split("---", 2)[1], r"(?im)^disable-model-invocation:\s*true")
                    policy = folder / "agents/openai.yaml"
                    if host == ".codex-plugin" and policy.exists():
                        self.assertNotRegex(policy.read_text(), r"(?im)^\s*allow_implicit_invocation:\s*false")

    def test_unwritable_target_is_one_line(self):
        blocker = Path(self.dir.name) / "file"
        blocker.write_text("x")
        code, out = run("init", "--path", str(blocker / "sub/stack.json"))
        self.assertNotEqual(code, 0)
        self.assertEqual(out, "ERR:config not writable\n")

    def test_utf8_roundtrip(self):
        run("init", "--path", self.path, "--repo", "o/r", "--owner-name", "Sh\u00e4ked \u05e9")
        self.assertIn("Sh\u00e4ked \u05e9", Path(self.path).read_bytes().decode("utf-8"))
        self.assertIn('encoding="utf-8-sig"', SCRIPT.read_text())
        self.assertEqual(run("check", "--path", self.path), (0, "ok\n"))

    def test_no_network(self):
        src = SCRIPT.read_text()
        for word in ("socket", "urllib", "http", "subprocess", "eval(", "exec(", "os.system"):
            self.assertNotIn(word, src)


NOTIFY = ROOT / "plugins/owner-updates/skills/owner-updates/scripts/notify.py"
TOKEN = "123456789:" + "a" * 30


def optional_members():
    members = json.loads((PLUGIN / "stack.json").read_text())["members"]
    return [m["name"] for m in members if not m["required"]]


class SetTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root = Path(self.dir.name)
        self.path = str(self.root / ".claude/stack.json")
        self.rule = str(self.root / "rule.md")
        run("init", "--path", self.path, "--repo", "o/r", "--owner-login", "me", "--owner-name", "Me")

    def set(self, key, value, *extra):
        return run("set", "--path", self.path, "--rule", self.rule, *extra, key, value)

    def cfg(self):
        return json.loads(Path(self.path).read_text())

    def refused(self, key, value, want):
        before = Path(self.path).read_bytes()
        self.assertEqual(self.set(key, value), (1, want + "\n"), (key, value))
        self.assertEqual(Path(self.path).read_bytes(), before)

    def notify(self, **env):
        base = {k: v for k, v in os.environ.items() if not k.startswith(("NOTIFY_", "TELEGRAM_"))}
        done = subprocess.run([sys.executable, "-I", str(NOTIFY), "--config", self.path, "--kind", "incident",
                               "--item", "1", "--title", "x"], capture_output=True, text=True, env={**base, **env})
        return done.returncode, done.stdout + done.stderr

    def test_init_then_set_keeps_unknown_key_refusal(self):
        self.assertEqual(self.set("telegram", "on"), (0, "set telegram\n"))
        self.assertEqual(run("check", "--path", self.path), (0, "ok\n"))
        c = self.cfg()
        Path(self.path).write_text(json.dumps({**c, "extra": 1}))
        self.assertIn("ERR:config unknown key", run("check", "--path", self.path)[1])
        Path(self.path).write_text(json.dumps(c))
        for key in ("bogus", "allowAll", "telegram.allowMerge", "roles.poll.allow", "telegram.token", "telegram.kinds.allow"):
            self.refused(key, "on", "ERR:set unknown key")
        self.assertNotIn("allow", Path(self.path).read_text().lower())

    def test_telegram_off_stops_sends(self):
        self.set("telegram", "on")
        self.assertNotIn("disabled", self.notify(NOTIFY_DRY_RUN="1")[1])
        self.set("telegram", "off")
        self.assertEqual(self.notify(), (0, "notify skipped: disabled\n"))
        self.set("telegram", "on")
        self.set("telegram.kinds.incident", "off")
        self.assertEqual(self.notify(), (0, "notify skipped: disabled\n"))

    def test_kinds_are_the_notify_kinds(self):
        code = "import sys, json; sys.path.insert(0, sys.argv[1]); import notify; print(json.dumps(list(notify.DEFAULTS['kinds'])))"
        done = subprocess.run([sys.executable, "-c", code, str(NOTIFY.parent)], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        for kind in json.loads(done.stdout):
            self.assertEqual(self.set(f"telegram.kinds.{kind}", "on"), (0, f"set telegram.kinds.{kind}\n"))
        self.refused("telegram.kinds.nope", "on", "ERR:set unknown key")
        self.assertEqual(list(self.cfg()["telegram"]["kinds"]), json.loads(done.stdout))

    def test_members_on_off_keep_other_keys_and_order(self):
        before = list(self.cfg())
        for key, value in (("metrics", "on"), ("permissions", "on"), ("metrics", "on")):
            self.assertEqual(self.set(f"members.{key}", value)[0], 0)
        self.assertEqual(self.cfg()["members"], ["metrics", "permissions"])
        self.assertEqual(list(self.cfg()), before + ["members"])
        self.assertEqual(self.set("members.metrics", "off")[0], 0)
        self.assertEqual(self.cfg()["members"], ["permissions"])
        self.assertEqual(run("check", "--path", self.path), (0, "ok\n"))
        self.assertTrue(Path(self.path).read_text().endswith("}\n"))

    def test_required_and_unknown_members_are_refused(self):
        self.refused("members.observability", "off", "ERR:set required member")
        self.refused("members.templated-responses", "on", "ERR:set required member")
        self.refused("members.nope", "on", "ERR:set unknown key")
        self.refused("members.metrics", "yes", "ERR:set value")

    def test_roles_change_and_refusals_leave_the_file_alone(self):
        for key, value in (("tier", "medium"), ("effort", "xhigh"), ("fallback", "high")):
            self.assertEqual(self.set(f"roles.poll.{key}", value)[0], 0)
        self.assertEqual(self.set("roles.child.fallback", "none")[0], 0)
        roles = self.cfg()["roles"]
        self.assertEqual(roles["poll"], {"tier": "medium", "effort": "xhigh", "fallback": "high"})
        self.assertNotIn("fallback", roles["child"])
        for key, value in (("roles.poll.tier", "missing"), ("roles.poll.tier", "bad value"), ("roles.poll.effort", "huge"),
                           ("roles.poll.fallback", "gone"), ("roles.poll.tier", "none"), ("roles.poll.tier", "small\n")):
            self.refused(key, value, "ERR:set value")
        self.refused("roles.nope.tier", "small", "ERR:set unknown key")
        self.refused("roles.poll.other", "small", "ERR:set unknown key")

    def test_reply_limits_are_positive_ints(self):
        self.assertEqual(self.set("reply.max_words", "80")[0], 0)
        self.assertEqual(self.set("reply.max_lines", "3")[0], 0)
        self.assertEqual(self.cfg()["reply"], {"max_words": 80, "max_lines": 3})
        for value in ("0", "-1", "abc", "1.5", "500", "", "1" * 12):
            self.refused("reply.max_words", value, "ERR:set value")
        self.refused("reply.hook", "off", "ERR:set unknown key")

    def test_bool_values_are_only_on_and_off(self):
        for value in ("yes", "true", "1", "ON", ""):
            self.refused("telegram", value, "ERR:set value")
            self.refused("telegram.kinds.deploy", value, "ERR:set value")

    def test_errors_never_echo_key_or_value(self):
        before = Path(self.path).read_bytes()
        for key, value in ((TOKEN, "on"), ("Allow" + TOKEN, "on"), ("roles.poll.tier", TOKEN), ("telegram", TOKEN),
                           ("members." + TOKEN, "on"), ("reply.max_words", TOKEN), ("members.metrics", TOKEN),
                           ("roles.poll.effort", "sk" + "-" + "a" * 30), ("roles.poll.fallback", "-" + TOKEN)):
            code, out = self.set(key, value)
            self.assertEqual(code, 1)
            self.assertNotIn("aaaa", out)
            self.assertEqual(len(out.splitlines()), 1)
        self.assertEqual(Path(self.path).read_bytes(), before)
        self.assertEqual(run("set", "--path", self.path, "telegram", "-" + TOKEN), (1, "ERR:set value\n"))
        for key, value in (("telegram", "-x"), ("telegram", "--X"), ("reply.max_words", "-1e5"), ("telegram", "-sk-" + "A" * 30)):
            self.assertEqual(run("set", "--path", self.path, key, value), (1, "ERR:set value\n"), value)
        self.assertEqual(run("set", "--path", self.path, "--", "telegram", "-" + TOKEN), (1, "ERR:set value\n"))
        self.assertEqual(Path(self.path).read_bytes(), before)

    def test_options_may_follow_the_words_and_a_missing_word_is_usage(self):
        self.assertEqual(run("set", "telegram", "on", "--path", self.path), (0, "set telegram\n"))
        self.assertEqual(run("set", "--path=" + self.path, "telegram", "off"), (0, "set telegram\n"))
        self.assertFalse(self.cfg()["telegram"]["enabled"])
        self.assertEqual(run("set", "--runtime", "claude", "--", "telegram", "on", "--path", self.path), (0, "set telegram\n"))
        for words in (("telegram",), (), ("telegram", "on", "extra"), ("telegram", "on", "extra", "sk-" + "a" * 30), ("telegram", "on", "--foo=" + TOKEN),
                      ("telegram", "on", "--path"), ("telegram", "on", "--runtime", "x" + TOKEN)):
            code, out = run("set", "--path", self.path, *words)
            self.assertEqual((code, out), (2, "ERR:usage; see --help\n"), words)

    def test_a_failed_rule_write_restores_the_config(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("stack_config_under_test", SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        real = mod.write_file
        mod.write_file = lambda path, data: False if path == self.rule else real(path, data)
        Path(self.rule).write_text("old rule\n")
        before = Path(self.path).read_bytes()
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()) as out:
            code = mod.main(["set", "--path", self.path, "--rule", self.rule, "roles.poll.tier", "high"])
        self.assertEqual((code, err.getvalue(), out.getvalue()), (1, "ERR:rule not writable\n", ""))
        self.assertEqual(Path(self.path).read_bytes(), before)
        self.assertEqual(Path(self.rule).read_text(), "old rule\n")
        self.assertEqual([p.name for p in Path(self.path).parent.iterdir()], ["stack.json"])

    def test_the_set_usage_error_never_echoes_a_word(self):
        secret = "sk-" + "a" * 30
        for words in (("--runtime", secret, "telegram", "on", "-h"), ("--", "telegram", "on", secret, "-h"),
                      ("telegram", "on", secret, "--", "-h")):
            self.assertEqual(run("set", *words), (2, "ERR:usage; see --help\n"), words)
        for argv in ((f"--runtime={secret}", "set", "telegram", "on"), (secret, "set"), ("set", secret), (secret, "set", "-h"),
                     ("check", "--path", "x", secret, "set"), ("session", "--runtime", secret, "set")):
            self.assertEqual(run(*argv), (2, "ERR:usage; see --help\n"), argv)

    def test_other_usage_errors_are_still_argparse_errors(self):
        for argv, text in ((("check", "--bogus"), "unrecognized arguments: --bogus"), (("session", "--runtime", "bogus"), "invalid choice: 'bogus'"),
                           (("bogus",), "invalid choice: 'bogus'")):
            code, out = run(*argv)
            self.assertEqual(code, 2, argv)
            self.assertIn(text, out)

    def test_a_failed_restore_is_reported(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("stack_config_restore_test", SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        Path(self.rule).write_text("old rule\n")
        calls = []

        def write(path, data):
            calls.append(path)
            return len(calls) == 1

        mod.write_file = write
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()) as out:
            code = mod.main(["set", "--path", self.path, "--rule", self.rule, "roles.poll.tier", "high"])
        self.assertEqual((code, err.getvalue(), out.getvalue()), (1, "ERR:rule not writable; config changed and not restored\n", ""))
        self.assertEqual(calls, [self.path, self.rule, self.path])

    def test_symlinked_rule_file_keeps_its_link(self):
        target = self.root / "real-rule.md"
        target.write_text("old\n")
        os.symlink(target, self.rule)
        self.assertEqual(self.set("roles.poll.tier", "high"), (0, f"set roles.poll.tier\nwrote {self.rule}\n"))
        self.assertTrue(os.path.islink(self.rule))
        self.assertEqual(target.read_text(), run("render-rule", "--path", self.path)[1])

    def test_a_planted_tmp_name_is_not_followed(self):
        victim = self.root / "victim"
        victim.write_text("keep\n")
        os.symlink(victim, self.path + ".tmp")
        self.assertEqual(self.set("telegram", "on")[0], 0)
        self.assertEqual(victim.read_text(), "keep\n")
        self.assertEqual(sorted(p.name for p in Path(self.path).parent.iterdir() if p.name.startswith(".stack-")), [])

    def test_config_mode_is_kept(self):
        os.chmod(self.path, 0o640)
        self.assertEqual(self.set("telegram", "on")[0], 0)
        self.assertEqual(os.stat(self.path).st_mode & 0o777, 0o640)

    def test_bad_config_is_refused_before_any_change(self):
        Path(self.path).write_text("not json")
        self.assertEqual(self.set("telegram", "on"), (1, "ERR:config unreadable\n"))
        self.assertEqual(Path(self.path).read_text(), "not json")
        Path(self.path).write_text('{"repo": "r"}')
        self.assertEqual(self.set("telegram", "on"), (1, "ERR:config invalid; run check\n"))
        self.assertEqual(Path(self.path).read_text(), '{"repo": "r"}')
        gone = str(self.root / "none.json")
        self.assertEqual(run("set", "--path", gone, "telegram", "on"), (1, "ERR:config unreadable\n"))
        self.assertFalse(os.path.exists(gone))

    def test_rule_is_rewritten_only_when_it_exists(self):
        self.assertEqual(self.set("roles.poll.tier", "medium"), (0, "set roles.poll.tier\n"))
        self.assertFalse(Path(self.rule).exists())
        Path(self.rule).write_text("old\n")
        self.assertEqual(self.set("telegram", "on"), (0, "set telegram\n"))
        self.assertEqual(Path(self.rule).read_text(), "old\n")
        self.assertEqual(self.set("roles.poll.tier", "high"), (0, f"set roles.poll.tier\nwrote {self.rule}\n"))
        self.assertEqual(Path(self.rule).read_text(), run("render-rule", "--path", self.path)[1])
        self.assertIn("poll: opus, effort low.", Path(self.rule).read_text())

    def test_codex_runtime_writes_the_codex_rule(self):
        agents = self.root / ".agents/stack-models.md"
        agents.parent.mkdir()
        agents.write_text("old\n")
        Path(self.rule).write_text("claude rule\n")
        out = run("set", "--path", self.path, "--runtime", "codex", "roles.poll.tier", "high", cwd=self.dir.name)
        self.assertEqual(out, (0, "set roles.poll.tier\nwrote .agents/stack-models.md\n"))
        self.assertEqual(agents.read_text(), run("render-rule", "--path", self.path, "--runtime", "codex")[1])
        self.assertIn("poll: Sol, effort low.", agents.read_text())
        self.assertEqual(Path(self.rule).read_text(), "claude rule\n")

    def test_unwritable_is_one_line(self):
        before = Path(self.path).read_bytes()
        def small_files():
            import resource
            import signal
            signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
            resource.setrlimit(resource.RLIMIT_FSIZE, (16, 16))

        done = subprocess.run([sys.executable, "-I", str(SCRIPT), "set", "--path", self.path, "telegram", "on"],
                              capture_output=True, text=True, preexec_fn=small_files)
        self.assertEqual((done.returncode, done.stdout + done.stderr), (1, "ERR:config not writable\n"))
        self.assertEqual(Path(self.path).read_bytes(), before)
        self.assertEqual([p.name for p in Path(self.path).parent.iterdir()], ["stack.json"])


class RepoTest(unittest.TestCase):
    """set repo: stack.json and the dispatcher board config carry the repository; init and set repo end with the APPS line."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root = Path(self.dir.name)
        self.path = str(self.root / ".claude/stack.json")
        self.board = self.root / ".claude/dispatcher-board.json"
        run("init", "--path", self.path, "--repo", "o/r", "--owner-login", "me", "--owner-name", "Me")

    def set_repo(self, value, runtime=None):
        return run("set", "--path", self.path, *(["--runtime", runtime] if runtime else []), "repo", value)

    def apps(self, out):
        self.assertTrue(out.splitlines()[-1].startswith("APPS "), out)
        entry = json.loads(out.splitlines()[-1][len("APPS "):])
        self.assertEqual(list(entry), ["repo", "board", "members", "stackVersion"])
        return entry

    def test_set_repo_round_trip(self):
        code, out = self.set_repo("New/name")
        self.assertEqual((code, out.splitlines()[0]), (0, "set repo"))
        self.assertEqual(json.loads(Path(self.path).read_text())["repo"], "New/name")
        self.assertEqual(self.set_repo("o/r")[0], 0)
        self.assertEqual(json.loads(Path(self.path).read_text())["repo"], "o/r")
        self.assertEqual(run("check", "--path", self.path), (0, "ok\n"))

    def test_board_config_repo_is_rewritten_and_its_other_bytes_are_not(self):
        self.board.parent.mkdir(parents=True, exist_ok=True)
        text = '{\n    "repo":  "o/r",   "board": 7,\n  "labels": {"owner": "owner"}, "footer": "x \\u00e9"\n}\n'
        self.board.write_text(text)
        self.assertEqual(self.set_repo("New/name")[0], 0)
        self.assertEqual(self.board.read_text(), text.replace('"o/r"', '"New/name"'))

    def test_board_config_without_a_repo_key_gets_one_and_stays_valid(self):
        self.board.write_text('{"board": 7}')
        self.assertEqual(self.set_repo("New/name")[0], 0)
        self.assertEqual(json.loads(self.board.read_text()), {"repo": "New/name", "board": 7})

    def test_board_config_absent_or_not_an_object_is_left_alone(self):
        self.assertEqual(self.set_repo("New/name")[0], 0)
        self.assertFalse(self.board.exists())
        self.board.write_text("[1, 2]")
        self.assertEqual(self.set_repo("Other/name")[0], 0)
        self.assertEqual(self.board.read_text(), "[1, 2]")

    def test_bad_names_are_refused_with_no_echo_and_no_write(self):
        self.board.write_text('{"repo": "o/r"}')
        before = (Path(self.path).read_bytes(), self.board.read_bytes())
        for bad in ("noslash", "a/b/c", "../x", "o/..", "./r", "o r/x", "o/r\x1b[2J", ""):
            self.assertEqual(self.set_repo(bad), (1, "ERR:set value\n"), repr(bad))
        self.assertEqual((Path(self.path).read_bytes(), self.board.read_bytes()), before)

    def test_apps_line_carries_the_board_number_and_the_members(self):
        self.board.write_text('{"repo": "o/r", "board": 7}')
        self.assertEqual(run("set", "--path", self.path, "members.metrics", "on")[0], 0)
        entry = self.apps(self.set_repo("New/name")[1])
        self.assertEqual((entry["repo"], entry["board"], entry["members"]), ("New/name", 7, ["metrics"]))

    def test_init_ends_with_the_apps_line(self):
        path = str(self.root / "fresh/.claude/stack.json")
        code, out = run("init", "--path", path, "--repo", "a/b")
        self.assertEqual(code, 0)
        entry = self.apps(out)
        self.assertEqual((entry["repo"], entry["board"], entry["members"]), ("a/b", None, []))

    def test_codex_runtime_sets_the_same_repo_and_apps_line(self):
        code, out = self.set_repo("New/name", runtime="codex")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.apps(out)["repo"], "New/name")
        self.assertEqual(json.loads(Path(self.path).read_text())["repo"], "New/name")


class MembersTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root = Path(self.dir.name)
        self.path = str(self.root / ".claude/stack.json")
        run("init", "--path", self.path, "--repo", "o/r", "--owner-login", "me", "--owner-name", "Me")

    def put(self, **keys):
        Path(self.path).write_text(json.dumps({**json.loads(Path(self.path).read_text()), **keys}))

    def settings(self, **plugins):
        (self.root / ".claude/settings.json").write_text(json.dumps({"enabledPlugins": plugins}))

    def required(self, value=True):
        members = json.loads((PLUGIN / "stack.json").read_text())["members"]
        return {m["name"] + "@shaked-plugins": value for m in members if m["required"]}

    def test_members_is_a_list_of_unique_optional_members(self):
        self.put(members=["metrics"])
        self.assertEqual(run("check", "--path", self.path), (0, "ok\n"))
        for bad in (["nope"], ["metrics", "metrics"], ["observability"], "metrics", [1], [["metrics"]], {"metrics": True}):
            self.put(members=bad)
            self.assertEqual(run("check", "--path", self.path), (1, "ERR:config members\n"), bad)
        self.put(members=[TOKEN])
        self.assertNotIn("aaaa", run("check", "--path", self.path)[1])

    def test_the_old_telegram_updates_name_is_refused(self):
        self.put(members=["telegram-updates"])
        self.assertEqual(run("check", "--path", self.path), (1, "ERR:config members\n"))
        self.put(members=[])
        self.assertEqual(run("set", "--path", self.path, "members.telegram-updates", "on")[1], "ERR:set unknown key\n")

    def test_drift_both_directions(self):
        self.put(members=["metrics"])
        self.settings(**self.required(), **{"metrics@shaked-plugins": False, "task-janitor@shaked-plugins": True})
        self.assertEqual(run("check", "--path", self.path),
                         (1, "ERR:members task-janitor enabled, not chosen\nERR:members metrics chosen, not enabled\n"))
        self.settings(**self.required(), **{"metrics@shaked-plugins": True})
        self.assertEqual(run("check", "--path", self.path), (0, "ok\n"))

    def test_required_false_is_drift(self):
        self.put(members=[])
        self.settings(**{**self.required(), "observability@shaked-plugins": False})
        self.assertEqual(run("check", "--path", self.path), (1, "ERR:members observability chosen, not enabled\n"))

    def test_dispatcher_is_off_until_a_host_chooses_it(self):
        self.put(members=[])
        self.settings(**self.required(), **{"dispatcher-board@shaked-plugins": True})
        self.assertEqual(run("check", "--path", self.path), (1, "ERR:members dispatcher-board enabled, not chosen\n"))
        self.settings(**self.required())
        self.assertEqual(run("check", "--path", self.path), (0, "ok\n"))
        self.put(members=["dispatcher-board"])
        self.assertEqual(run("session", "--root", str(self.root))[0], 0)
        plugins = json.loads((self.root / ".claude/settings.json").read_text())["enabledPlugins"]
        self.assertIs(plugins["dispatcher-board@shaked-plugins"], True)
        self.assertEqual(run("check", "--path", self.path), (0, "ok\n"))

    def test_no_members_key_or_no_settings_means_no_drift(self):
        self.settings(**{"metrics@shaked-plugins": True})
        self.assertEqual(run("check", "--path", self.path), (0, "ok\n"))
        self.put(members=["metrics"])
        (self.root / ".claude/settings.json").unlink()
        self.assertEqual(run("check", "--path", self.path), (0, "ok\n"))

    def test_unreadable_settings_is_one_line(self):
        self.put(members=[])
        for text in ("{nope", '{"enabledPlugins": 3}', "[]"):
            (self.root / ".claude/settings.json").write_text(text)
            self.assertEqual(run("check", "--path", self.path), (1, "ERR:settings unreadable\n"), text)

    def test_other_marketplaces_and_other_plugins_are_not_drift(self):
        self.put(members=[])
        self.settings(**self.required(), **{"metrics@other": True, "pstack@cursor-plugins": True})
        self.assertEqual(run("check", "--path", self.path), (0, "ok\n"))

    def test_session_enables_chosen_members_but_never_permissions(self):
        self.put(members=["metrics", "permissions", "owner-updates"])
        self.assertEqual(run("session", "--root", str(self.root))[0], 0)
        plugins = json.loads((self.root / ".claude/settings.json").read_text())["enabledPlugins"]
        self.assertTrue(plugins["metrics@shaked-plugins"] and plugins["owner-updates@shaked-plugins"])
        self.assertNotIn("permissions@shaked-plugins", plugins)
        self.assertEqual(run("check", "--path", self.path), (1, "ERR:members permissions chosen, not enabled\n"))

    def test_session_keeps_an_explicit_false_and_ignores_a_bad_list(self):
        self.put(members=["metrics"])
        self.settings(**{"metrics@shaked-plugins": False})
        run("session", "--root", str(self.root))
        self.assertFalse(json.loads((self.root / ".claude/settings.json").read_text())["enabledPlugins"]["metrics@shaked-plugins"])
        (self.root / ".claude/settings.json").unlink()
        self.put(members=["nope", 3])
        self.assertEqual(run("session", "--root", str(self.root))[0], 0)
        self.assertNotIn("nope@shaked-plugins", (self.root / ".claude/settings.json").read_text())

    def test_every_optional_member_is_in_the_marketplace(self):
        names = {e["name"] for e in json.loads((ROOT / ".claude-plugin/marketplace.json").read_text())["plugins"]}
        self.assertLessEqual(set(optional_members()), names)


class RequiresTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root = Path(self.dir.name) / ".claude"
        self.stack = Path(self.dir.name) / "stack.json"
        self.stack.write_text(json.dumps({"requires": [
            {"plugin": "pstack", "source": "x/y"},
            {"set": "pstack", "skills": ["ketchup", "unslop"]},
            {"set": "mattpocock-skills", "source": "x/z", "skills": ["to-spec"]},
        ]}))

    def isolated(self):
        home, data = Path(self.dir.name) / "home", Path(self.dir.name) / "data"
        home.mkdir(exist_ok=True)
        data.mkdir(exist_ok=True)
        return {"PATH": "/usr/bin:/bin", "HOME": str(home), "XDG_DATA_HOME": str(data)}

    def run_requires(self, *extra, roots=None):
        args = ["--root", str(self.root)] if roots is None else [a for r in roots for a in ("--root", str(r))]
        return run("requires", "--stack", str(self.stack), *args, *extra, env=self.isolated(), cwd=self.dir.name)

    def install_pstack(self, skills=("ketchup", "unslop")):
        base = self.root / "plugins"
        base.mkdir(parents=True, exist_ok=True)
        (base / "installed_plugins.json").write_text(json.dumps({"plugins": {"pstack@cursor-plugins": [{}]}}))
        for name in skills:
            d = base / "cache/cursor-plugins/pstack/1.0/skills" / name
            d.mkdir(parents=True)
            (d / "SKILL.md").write_text("x")

    def test_missing_is_one_line_and_exits_nonzero(self):
        code, out = self.run_requires()
        self.assertEqual(code, 1)
        self.assertEqual(out, "ERR:requires missing pstack, mattpocock-skills:to-spec\n")

    def test_missing_skill_of_installed_plugin_is_named(self):
        self.install_pstack(skills=("ketchup",))
        self.assertEqual(self.run_requires(), (1, "ERR:requires missing pstack:unslop, mattpocock-skills:to-spec\n"))

    def test_root_skill_in_archive_needs_a_matching_export_and_file(self):
        self.stack.write_text(json.dumps({"requires": [{"set": "writer", "skills": ["writer"]}]}))
        for runtime, paths in (("claude", ["./"]), ("codex", "./")):
            base = self.root / "plugins/cache/market/writer/1"
            manifest = base / f".{runtime}-plugin/plugin.json"
            manifest.parent.mkdir(parents=True)
            manifest.write_text(json.dumps({"name": "writer", "skills": paths}))
            self.assertEqual(self.run_requires(), (1, "ERR:requires missing writer:writer\n"))
            (base / "SKILL.md").write_text("name: writer")
            self.assertEqual(self.run_requires(), (0, "ok\n"))
            manifest.write_text(json.dumps({"name": "other", "skills": paths}))
            self.assertEqual(self.run_requires(), (1, "ERR:requires missing writer:writer\n"))
            shutil.rmtree(base)

    def test_nested_skill_must_be_exported_by_the_requested_plugin(self):
        self.install_pstack()
        base = self.root / "plugins/cache/shaked-plugins/mattpocock-skills/1.0"
        manifest = base / ".claude-plugin/plugin.json"
        manifest.parent.mkdir(parents=True)
        nested = base / "skills/engineering/to-spec/SKILL.md"
        nested.parent.mkdir(parents=True)
        nested.write_text("x")
        missing = (1, "ERR:requires missing mattpocock-skills:to-spec\n")
        manifest.write_text(json.dumps({"skills": ["./skills/engineering/tdd"]}))
        self.assertEqual(self.run_requires(), missing)
        manifest.write_text(json.dumps({"skills": ["./skills/engineering/to-spec"]}))
        self.assertEqual(self.run_requires(), (0, "ok\n"))
        nested.unlink()
        self.assertEqual(self.run_requires(), missing)

    def test_standalone_skill_dir_counts(self):
        self.install_pstack()
        d = self.root / "skills/to-spec"
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text("x")
        self.assertEqual(self.run_requires(), (0, "ok\n"))

    def test_installed_names_cover_codex(self):
        names = ("pstack", "ketchup", "unslop")
        self.assertEqual(self.run_requires("--installed", *names, "mattpocock-skills:to-spec"), (0, "ok\n"))
        self.assertEqual(self.run_requires("--installed", *names, "to-spec")[0], 0)
        self.assertEqual(self.run_requires("--installed", "pstack"),
                         (1, "ERR:requires missing pstack:ketchup, pstack:unslop, mattpocock-skills:to-spec\n"))

    def test_dependency_tool_packages_layout_counts(self):
        for name in ("pstack", "mattpocock-skills"):
            for skill in {"pstack": ("ketchup", "unslop"), "mattpocock-skills": ("to-spec",)}[name]:
                d = self.root / "packages" / name / "abc123" / "skills" / skill
                d.mkdir(parents=True)
                (d / "SKILL.md").write_text("x")
        self.assertEqual(self.run_requires(), (0, "ok\n"))

    def test_item_with_plugin_and_skills_is_refused(self):
        self.stack.write_text(json.dumps({"requires": [{"plugin": "pstack", "set": "pstack", "skills": ["ketchup"]}]}))
        self.assertEqual(self.run_requires(), (1, "ERR:requires unreadable\n"))
        self.stack.write_text(json.dumps({"requires": [{"plugin": "pstack", "skills": ["ketchup"]}]}))
        self.assertEqual(self.run_requires(), (1, "ERR:requires unreadable\n"))

    def test_synced_folder_counts_with_and_without_suffix(self):
        for plugin, suffix in (("pstack", ""), ("mattpocock-skills", "~g2")):
            for skill in {"pstack": ("ketchup", "unslop"), "mattpocock-skills": ("to-spec",)}[plugin]:
                d = self.root / "plugins/synced/some-id" / (plugin + suffix) / "skills" / skill
                d.mkdir(parents=True)
                (d / "SKILL.md").write_text("x")
        self.assertEqual(self.run_requires(), (0, "ok\n"))
        self.stack.write_text(json.dumps({"requires": [{"plugin": "pstack"}, {"plugin": "mattpocock-skills"}]}))
        self.assertEqual(self.run_requires(), (0, "ok\n"))
        self.stack.write_text(json.dumps({"requires": [{"plugin": "other"}]}))
        self.assertEqual(self.run_requires(), (1, "ERR:requires missing other\n"))

    def test_default_roots_include_the_ai_deps_state_folders(self):
        data = Path(self.dir.name) / "data"
        for rt, plugin, skill in (("claude", "pstack", "ketchup"), ("codex", "mattpocock-skills", "to-spec")):
            d = data / "ai-deps/.state" / rt / "packages" / plugin / "h1" / "skills" / skill
            d.mkdir(parents=True)
            (d / "SKILL.md").write_text("x")
        self.stack.write_text(json.dumps({"requires": [
            {"plugin": "pstack"}, {"set": "pstack", "skills": ["ketchup"]},
            {"plugin": "mattpocock-skills"}, {"set": "mattpocock-skills", "skills": ["to-spec"]}]}))
        home = Path(self.dir.name) / "home"
        home.mkdir()
        env = {"PATH": "/usr/bin:/bin", "HOME": str(home), "XDG_DATA_HOME": str(data)}
        p = subprocess.run([sys.executable, "-I", str(SCRIPT), "requires", "--stack", str(self.stack)],
                           capture_output=True, text=True, env=env, cwd=str(home))
        self.assertEqual((p.returncode, p.stdout + p.stderr), (0, "ok\n"))
        env["XDG_DATA_HOME"] = str(home / "none")
        p = subprocess.run([sys.executable, "-I", str(SCRIPT), "requires", "--stack", str(self.stack)],
                           capture_output=True, text=True, env=env, cwd=str(home))
        self.assertEqual(p.returncode, 1)

    def test_root_adds_to_the_default_folders(self):
        for skill in ("ketchup", "unslop"):
            d = Path(self.dir.name) / "home/.claude/plugins/synced/id/pstack/skills" / skill
            d.mkdir(parents=True)
            (d / "SKILL.md").write_text("x")
        extra = Path(self.dir.name) / "x"
        d = extra / "packages/mattpocock-skills/h1/skills/to-spec"
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text("x")
        self.assertEqual(self.run_requires(roots=[extra]), (0, "ok\n"))
        self.assertEqual(self.run_requires(roots=[]), (1, "ERR:requires missing mattpocock-skills:to-spec\n"))

    def test_installed_names_scan_only_the_codex_and_agents_roots(self):
        home = Path(self.dir.name) / "home"
        claude = home / ".claude"
        for skill in ("ketchup", "unslop"):
            d = claude / "plugins/cache/cursor-plugins/pstack/1.0/skills" / skill
            d.mkdir(parents=True)
            (d / "SKILL.md").write_text("x")
        (claude / "plugins").mkdir(exist_ok=True)
        (claude / "plugins/installed_plugins.json").write_text(json.dumps({"plugins": {"pstack@cursor-plugins": [{}]}}))
        d = claude / "skills/to-spec"
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text("x")
        env = {"PATH": "/usr/bin:/bin", "HOME": str(home), "XDG_DATA_HOME": str(Path(self.dir.name) / "data")}

        def requires(*extra):
            return run("requires", "--stack", str(self.stack), *extra, env=env, cwd=self.dir.name)

        self.assertEqual(requires(), (0, "ok\n"))
        self.assertEqual(requires("--installed"), (1, "ERR:requires missing pstack, mattpocock-skills:to-spec\n"))
        d = home / ".codex/skills/to-spec"
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text("x")
        self.assertEqual(requires("--installed"), (1, "ERR:requires missing pstack\n"))

    def test_trailing_newline_in_a_name_is_refused(self):
        for item in ({"set": "p", "skills": ["x\n"]}, {"set": "p\n", "skills": ["x"]}, {"plugin": "p\n"}):
            with self.subTest(item=item):
                self.stack.write_text(json.dumps({"requires": [item]}))
                self.assertEqual(self.run_requires(), (1, "ERR:requires unreadable\n"))

    def test_plugin_cache_dir_counts_without_the_listing(self):
        self.install_pstack()
        (self.root / "plugins/installed_plugins.json").unlink()
        self.assertEqual(self.run_requires("--installed", "to-spec"), (0, "ok\n"))

    def test_unusable_requires_is_one_line(self):
        for bad in ('{"requires": 5}', "{}", "not json", '{"requires": [{"plugin": "a b"}]}',
                    '{"requires": [{"set": "s", "skills": []}]}', '{"requires": [{"plugin": "p", "x": 1}]}'):
            with self.subTest(bad=bad):
                self.stack.write_text(bad)
                self.assertEqual(self.run_requires(), (1, "ERR:requires unreadable\n"))

    def test_shipped_requires_names_outside_skills_only(self):
        got = json.loads((PLUGIN / "stack.json").read_text())["requires"]
        plugins = [r["plugin"] for r in got if "plugin" in r]
        skills = {(r["set"], n) for r in got if "set" in r for n in r["skills"]}
        self.assertEqual(plugins, ["pstack"])
        self.assertIn(("mattpocock-skills", "to-spec"), skills)
        self.assertIn(("pstack", "ketchup"), skills)
        members = {m["name"] for m in json.loads((PLUGIN / "stack.json").read_text())["members"]}
        self.assertNotIn("pstack", members)
        for name in {n for _, n in skills} | set(plugins):
            self.assertFalse(any(p.name == name for p in (PLUGIN.parent).iterdir()), name)

    def test_shipped_requires_run_against_default_stack_file(self):
        code, out = run("requires", "--root", str(self.root), env=self.isolated(), cwd=self.dir.name)
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("ERR:requires missing pstack, "))
        self.assertEqual(len(out.splitlines()), 1)


def module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("stack_config_start_test", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class StartDispatcherTest(unittest.TestCase):
    TOOLS = ("poll.sh", "board-edit.py", "merge-at-sha.sh")

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root = Path(self.dir.name).resolve()
        self.path = str(self.root / ".claude/stack.json")
        self.board = self.root / ".claude/dispatcher-board.json"
        self.skill = self.root / "skills/dispatcher-board"
        run("init", "--path", self.path, "--repo", "o/r", "--owner-login", "me", "--owner-name", "Me")
        self.board.write_text(json.dumps({"repo": "o/r", "board": 7}))
        for name in self.TOOLS:
            (self.skill / "scripts" / name).parent.mkdir(parents=True, exist_ok=True)
            (self.skill / "scripts" / name).write_text("")

    def start(self, *extra, folder=None):
        return run("start-dispatcher", "--path", self.path, "--board-config", str(self.board),
                   "--board-skill-dir", str(self.skill) if folder is None else folder, *extra)

    def tree(self):
        return {str(p.relative_to(self.root)): p.read_bytes() for p in sorted(self.root.rglob("*")) if p.is_file()}

    def test_prints_the_prompt_and_the_tools_for_that_session(self):
        folder = self.skill
        want = (f"Start the dispatcher for o/r, board issue #7: load the dispatcher-board skill and follow its fresh start.\n\n"
                f"Pre-approve for this session only:\n"
                f"Bash(timeout 300 bash {folder}/scripts/poll.sh:*)\n"
                f"Bash(python3 -I {folder}/scripts/board-edit.py:*)\n"
                f"Bash(bash {folder}/scripts/merge-at-sha.sh:*)\n")
        self.assertEqual(self.start(), (0, want))

    def test_codex_prints_only_the_prompt(self):
        code, out = self.start("--runtime", "codex")
        self.assertEqual(code, 0)
        self.assertNotIn("Bash(", out)
        self.assertEqual(out.splitlines(), ["Start the dispatcher for o/r, board issue #7: load the dispatcher-board skill and follow its fresh start."])

    def test_nothing_is_created_or_written(self):
        before = self.tree()
        for extra in ((), ("--runtime", "codex")):
            self.assertEqual(self.start(*extra)[0], 0)
        self.assertEqual(self.tree(), before)
        source = SCRIPT.read_text()
        self.assertNotIn("create_trigger", source)
        self.assertNotIn("schedule", source.lower())

    def test_the_prompt_names_no_model_id_or_model(self):
        mod = module()
        names = {n for tier in mod.TIERS.values() for n in tier.values()} | {"opus", "sonnet", "haiku", "fable", "luna", "terra", "sol"}
        texts = [self.start()[1], self.start("--runtime", "codex")[1], (PLUGIN / "skills/setup/templates/start-dispatcher.md").read_text()]
        for text in texts:
            self.assertIsNone(mod.IDLIKE.search(text))
            self.assertIsNone(test_skill_budget.MODEL_ID.search(text))
            for name in names:
                self.assertIsNone(re.search(rf"\b{re.escape(name)}\b", text, re.I), name)

    def test_each_tool_line_is_the_form_the_dispatcher_board_text_uses(self):
        text = "\n".join(p.read_text() for p in (ROOT / "plugins/dispatcher-board").rglob("*.md"))
        lines = [l for l in self.start()[1].splitlines() if l.startswith("Bash(")]
        self.assertEqual(len(lines), 3)
        for line in lines:
            form = line[len("Bash("):-len(":*)")].replace(str(self.skill), "<skill dir>")
            self.assertIn(form, text, form)

    def refused(self, want, **kw):
        before = self.tree()
        self.assertEqual(self.start(**kw), (1, want + "\n"))
        self.assertEqual(self.tree(), before)

    def test_a_bad_stack_config_is_refused(self):
        Path(self.path).write_text(json.dumps({"repo": "o/r"}))
        self.refused("ERR:config invalid; run check")
        Path(self.path).unlink()
        self.refused("ERR:config unreadable")

    def test_a_board_that_is_not_a_positive_number_is_refused(self):
        for text in ("", "{", "[]", "{}", '{"repo": "o/r", "board": 0}', '{"repo": "o/r", "board": -3}', '{"repo": "o/r", "board": true}',
                     '{"repo": "o/r", "board": "7"}', '{"repo": "o/r", "board": 7.5}'):
            self.board.write_text(text)
            self.refused("ERR:start no board")
        self.board.unlink()
        self.refused("ERR:start no board")

    def test_a_repository_that_differs_or_is_malformed_is_refused(self):
        for repo in ("x/y", "", None):
            self.board.write_text(json.dumps({"repo": repo, "board": 7}))
            self.refused("ERR:start repo")
        for repo in ("no-slash", "a b/c", "a/b/c", "a/b;c"):
            cfg = json.loads(Path(self.path).read_text())
            Path(self.path).write_text(json.dumps({**cfg, "repo": repo}))
            self.board.write_text(json.dumps({"repo": repo, "board": 7}))
            self.refused("ERR:start repo")

    def test_a_skill_dir_that_is_not_the_board_skill_is_refused(self):
        secret = "sk-" + "a" * 30
        for folder in ("relative/dir", secret, "", str(self.skill) + " x", str(self.skill) + ";x", str(self.skill) + "'", "/no/such/dir",
                       str(self.skill / "scripts"), "/" + "a" * 30 + "$HOME"):
            code, out = self.start(folder=folder)
            self.assertEqual((code, out), (1, "ERR:start skill dir\n"), folder)
        (self.skill / "scripts/merge-at-sha.sh").unlink()
        self.refused("ERR:start skill dir")

    def test_an_id_shaped_output_is_redacted(self):
        odd = self.root / "ghp_" / "dispatcher-board"
        for name in self.TOOLS:
            (odd / "scripts").mkdir(parents=True, exist_ok=True)
            (odd / "scripts" / name).write_text("")
        code, out = self.start(folder=str(odd))
        self.assertEqual((code, out), (1, "ERR:start redacted\n"))

    def test_usage_errors_never_echo_a_word(self):
        secret = "sk-" + "a" * 30
        for argv in (("start-dispatcher", "--runtime", secret), (secret, "start-dispatcher"), ("start-dispatcher", secret),
                     ("start-dispatcher", f"--board-skill-dir={secret}", "--bogus"), (f"--runtime={secret}", "start-dispatcher"),
                     ("start-dispatcher", "--board", secret), ("start-dispatcher", "--runtime", secret, "-h")):
            self.assertEqual(run(*argv), (2, "ERR:usage; see --help\n"), argv)
        self.assertEqual(run("start-dispatcher", "--path", self.path)[0], 1)


SWAP_DRIVER = """
import importlib.util, os, sys
script, target, rules = sys.argv[1:4]
spec = importlib.util.spec_from_file_location("stack_config", script)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
swapped = []

def swap():
    if not swapped:
        swapped.append(True)
        os.unlink(target)
        os.mkfifo(target)

real_isfile, real_open = os.path.isfile, os.open

def isfile(path):
    if path == target:
        swap()
        return True
    return real_isfile(path)

def open_path(path, *args, **kwargs):
    if path == target:
        swap()
    return real_open(path, *args, **kwargs)

os.path.isfile, os.open = isfile, open_path
sys.exit(module.main(["agents-md", "--path", target, "--rules", rules]))
"""
SWAP_BACK_DRIVER = """
import importlib.util, os, sys
script, target, rules = sys.argv[1:4]
spec = importlib.util.spec_from_file_location("stack_config", script)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
real_open, done = os.open, []

def open_path(path, *args, **kwargs):
    if path == target and not done:
        done.append(True)
        os.unlink(target)
        os.symlink("/proc/self/status", target)
        fd = real_open(path, *args, **kwargs)
        os.unlink(target)
        with open(target, "w") as f:
            f.write("plain text\\n")
        return fd
    return real_open(path, *args, **kwargs)

os.open = open_path
sys.exit(module.main(["agents-md", "--path", target, "--rules", rules]))
"""


class AgentsMdTest(unittest.TestCase):
    STACK = ("Never widen a permission, except installing the reviewed permissions member after the owner says yes, "
             "in that turn, to the exact rules shown.")
    HOST = "Deploys go out from the main branch through the release workflow, and the owner approves every migration by hand."
    OLD = "Old release text says every deploy waits for the nightly audit and a second reviewer before anything ships."
    NEW = "New release text says every deploy goes out at once after the green check and the owner's yes in that turn."

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root = Path(self.dir.name)
        self.rules = self.root / "rules.md"
        self.rules.write_text(f"# Rules\n\n{self.STACK}\n")
        self.file = self.root / "AGENTS.md"
        self.write(f"Requires the stack and its required skills.\n\n{self.HOST}\n\n{self.STACK}\n\nShort line here.\n")

    def write(self, text):
        self.file.write_text(text)

    def agents(self, *extra):
        return run("agents-md", "--path", str(self.file), "--rules", str(self.rules), *extra)

    def test_reports_words_and_the_repeated_paragraph_without_its_text(self):
        count = test_words_budget.count(self.file.read_bytes())
        self.assertEqual(self.agents(), (0, f"words {count}\nrepeats line 5 (100%)\n"))

    def test_trim_prints_the_file_without_the_repeat_and_changes_nothing(self):
        before = self.file.read_bytes()
        want = f"Requires the stack and its required skills.\n\n{self.HOST}\n\nShort line here.\n"
        self.assertEqual(self.agents("--trim"), (0, want))
        self.assertEqual(self.file.read_bytes(), before)
        self.agents()
        self.assertEqual(self.file.read_bytes(), before)

    def test_the_first_line_and_host_only_text_are_kept(self):
        self.write(f"Requires the stack and its required skills.\n\n{self.HOST}\n")
        self.assertEqual(self.agents("--trim"), (0, self.file.read_text()))
        self.assertEqual(self.agents()[1].splitlines()[1:], [])
        self.write("Requires the stack and its required skills. " + self.STACK + "\n")
        self.assertEqual(self.agents()[1].splitlines()[1:], [])

    def test_a_flagged_last_paragraph_leaves_one_newline(self):
        self.write(f"{self.HOST}\n\n\n{self.STACK}\n\n")
        self.assertEqual(self.agents("--trim"), (0, f"{self.HOST}\n"))
        self.write(f"{self.STACK}\n")
        self.assertEqual(self.agents("--trim"), (0, ""))

    def test_short_paragraphs_and_fenced_blocks_are_not_split(self):
        self.write(f"```\n{self.STACK}\n\nsecond\n```\n\nOne two three four five six seven.\n")
        self.assertRegex(self.agents()[1], r"\nrepeats line 1 \(\d+%\)\n$")
        self.write("One two three four five six seven.\n")
        self.assertEqual(self.agents()[1].splitlines()[1:], [])

    def test_a_partial_match_below_the_threshold_is_kept(self):
        half = self.STACK.split()
        self.write(" ".join(half[:10]) + " and then something the stack never says about the host deploy and its release train now.\n")
        self.assertEqual(self.agents()[1].splitlines()[1:], [])

    def test_a_secret_in_the_file_is_never_printed(self):
        secret = "sk-" + "a" * 30
        self.write(f"{self.HOST} {secret}\n\n{self.STACK}\n")
        code, out = self.agents()
        self.assertEqual(code, 0)
        self.assertNotIn("aaaa", out)
        self.assertEqual(self.agents("--trim"), (1, "ERR:agents-md redacted\n"))

    def test_a_missing_or_unreadable_file_is_one_line(self):
        fifo = self.root / "pipe.md"
        os.mkfifo(fifo)
        for target in (self.root / "nope.md", self.root, fifo, Path("/dev/null")):
            self.assertEqual(run("agents-md", "--path", str(target), "--rules", str(self.rules)), (1, "ERR:agents-md unreadable\n"))
        self.file.write_bytes(b"\xff\xfe\x00bad")
        self.assertEqual(self.agents(), (1, "ERR:agents-md unreadable\n"))

    def test_a_path_swapped_for_a_fifo_before_the_open_is_refused_not_blocked_on(self):
        try:
            done = subprocess.run([sys.executable, "-I", "-c", SWAP_DRIVER, str(SCRIPT), str(self.file), str(self.rules)],
                                  capture_output=True, text=True, timeout=30)
        except subprocess.TimeoutExpired:
            self.fail("agents-md blocked on the FIFO that replaced the file")
        self.assertEqual((done.returncode, done.stdout + done.stderr), (1, "ERR:agents-md unreadable\n"))

    @unittest.skipUnless(os.path.exists("/proc/self/status") and os.path.exists("/sys/devices/system/cpu/online"), "needs Linux /proc and /sys")
    def test_proc_and_sys_files_are_refused_even_through_a_link(self):
        link = self.root / "status-link"
        os.symlink("/proc/self/status", link)
        for target in ("/proc/self/status", "/sys/devices/system/cpu/online", str(link)):
            self.assertEqual(run("agents-md", "--path", target, "--rules", str(self.rules)), (1, "ERR:agents-md unreadable\n"), target)

    def test_a_fifo_with_a_blocked_writer_is_refused_and_never_opened(self):
        fifo = self.root / "writer.md"
        os.mkfifo(fifo)
        writer = subprocess.Popen([sys.executable, "-I", "-c", "import sys; print('ready', flush=True); open(sys.argv[1], 'wb').write(b'x')", str(fifo)],
                                  stdout=subprocess.PIPE, text=True)
        try:
            self.assertEqual(writer.stdout.readline(), "ready\n")
            self.assertEqual(self.agents_for(fifo), (1, "ERR:agents-md unreadable\n"))
            self.assertIsNone(writer.poll())
        finally:
            writer.kill()
            writer.wait()
            writer.stdout.close()

    def agents_for(self, path):
        return run("agents-md", "--path", str(path), "--rules", str(self.rules))

    @unittest.skipUnless(os.path.exists("/proc/self/fd"), "needs Linux /proc")
    def test_a_descriptor_that_holds_a_proc_file_is_refused_after_a_swap_back(self):
        done = subprocess.run([sys.executable, "-I", "-c", SWAP_BACK_DRIVER, str(SCRIPT), str(self.file), str(self.rules)],
                              capture_output=True, text=True, timeout=30)
        self.assertEqual((done.returncode, done.stdout + done.stderr), (1, "ERR:agents-md unreadable\n"))

    def test_a_prerelease_ranks_below_its_release(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("stack_config_under_test", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertLess(module.version_key("1.0.0-rc1"), module.version_key("1.0.0"))
        self.assertEqual(sorted(["1.0.0", "1.0.0-rc1", "1.10.0", "1.9.0"], key=module.version_key),
                         ["1.0.0-rc1", "1.0.0", "1.9.0", "1.10.0"])

    def test_names_that_are_not_versions_sort_after_numeric_versions_by_name(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("stack_config_under_test", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        names = ["9f3c2ab", "1.10.0", "b77e0c1", "1.9.0", "1.0.0-rc1", "1.0.0"]
        self.assertEqual(sorted(names, key=module.version_key), ["1.0.0-rc1", "1.0.0", "1.9.0", "1.10.0", "9f3c2ab", "b77e0c1"])

    def test_the_shipped_skills_are_in_the_corpus(self):
        text = (ROOT / "plugins/templated-responses/skills/templated-responses/SKILL.md").read_text()
        paragraph = max(text.split("\n\n")[1:], key=lambda p: len(p.split()))
        self.write(f"{self.HOST}\n\n{paragraph.strip()}\n")
        code, out = run("agents-md", "--path", str(self.file))
        self.assertEqual(code, 0)
        self.assertIn("repeats line 3 (", out)

    def test_the_cache_layout_finds_the_members_too(self):
        text = (ROOT / "plugins/templated-responses/skills/templated-responses/SKILL.md").read_text()
        paragraph = max(text.split("\n\n")[1:], key=lambda p: len(p.split()))
        market = self.root / "cache/shaked-plugins"
        for name in ("shaked-stack", "templated-responses"):
            shutil.copytree(ROOT / "plugins" / name, market / name / "1.0.0")
        self.write(f"{self.HOST}\n\n{paragraph.strip()}\n")
        script = market / "shaked-stack/1.0.0/skills/setup/scripts/stack-config.py"
        done = subprocess.run([sys.executable, "-I", str(script), "agents-md", "--path", str(self.file)], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0)
        self.assertIn("repeats line 3 (", done.stdout)

    def test_only_the_newest_cache_version_of_a_member_counts(self):
        market = self.root / "cache/shaked-plugins"
        shutil.copytree(ROOT / "plugins/shaked-stack", market / "shaked-stack/1.0.0")
        for version, text in (("1.9.0", self.OLD), ("1.10.0", self.NEW)):
            folder = market / "templated-responses" / version / "skills/templated-responses"
            folder.mkdir(parents=True)
            (folder / "SKILL.md").write_text(f"# Skill\n\n{text}\n")
        script = market / "shaked-stack/1.0.0/skills/setup/scripts/stack-config.py"

        def report(paragraph):
            self.write(f"{self.HOST}\n\n{paragraph}\n")
            return subprocess.run([sys.executable, "-I", str(script), "agents-md", "--path", str(self.file)],
                                  capture_output=True, text=True, timeout=30).stdout

        self.assertNotIn("repeats", report(self.OLD))
        self.assertIn("repeats line 3 (", report(self.NEW))

    def test_usage_errors_never_echo_a_word(self):
        secret = "sk-" + "a" * 30
        for argv in (("agents-md", "--bogus", secret), (secret, "agents-md"), ("agents-md", "--trim=" + secret), ("agents-md", "--tri", secret)):
            self.assertEqual(run(*argv), (2, "ERR:usage; see --help\n"), argv)


class PluginFilesTest(unittest.TestCase):
    def manifest(self, host):
        return json.loads((PLUGIN / host / "plugin.json").read_text())

    def test_claude_dependencies_are_the_whole_marketplace(self):
        """One install brings everything: every marketplace plugin but the dispatcher, required members included."""
        listed = [p["name"] for p in json.loads((ROOT / ".claude-plugin/marketplace.json").read_text())["plugins"]]
        dependencies = self.manifest(".claude-plugin")["dependencies"]
        self.assertEqual(dependencies, [n for n in listed if n not in ("shaked-stack", "dispatcher-board")])
        members = json.loads((PLUGIN / "stack.json").read_text())["members"]
        required = sorted(m["name"] for m in members if m["required"])
        self.assertEqual(required, ["artifact-style", "layers", "observability", "templated-responses"])
        self.assertLessEqual(set(required), set(dependencies))

    def test_installer_takes_its_list_from_the_marketplace(self):
        """A plugin that reaches main is installed by the next run: the installer names only the stack and the one it skips."""
        script = (ROOT / "install.sh").read_text()
        listed = [p["name"] for p in json.loads((ROOT / ".claude-plugin/marketplace.json").read_text())["plugins"]]
        named = [name for name in listed if re.search(rf"(?<![a-z0-9-]){re.escape(name)}(?![a-z0-9-@])", script)]
        self.assertEqual(named, ["dispatcher-board", "shaked-stack"])
        self.assertIn("SKIP=dispatcher-board", script)

    def test_outside_plugins_come_from_their_own_repositories_at_a_pinned_commit(self):
        for path in (".claude-plugin/marketplace.json", ".agents/plugins/marketplace.json"):
            entries = {p["name"]: p for p in json.loads((ROOT / path).read_text())["plugins"]}
            for name in ("pstack", "mattpocock-skills", "humanizer"):
                source = entries[name]["source"]
                self.assertRegex(source["sha"], "^[0-9a-f]{40}$", (path, name))
                self.assertFalse((ROOT / "plugins" / name).exists(), name)

    def test_codex_manifest_has_no_dependency_key(self):
        self.assertNotIn("dependencies", self.manifest(".codex-plugin"))

    def test_telegram_member_is_optional_and_not_planned(self):
        members = {m["name"]: m for m in json.loads((PLUGIN / "stack.json").read_text())["members"]}
        self.assertFalse(members["owner-updates"]["required"])
        self.assertNotIn("status", members["owner-updates"])

    def test_dry_run_uses_direct_transport_config(self):
        text = (PLUGIN / "skills/setup/references/telegram.md").read_text()
        line = next(l for l in text.splitlines() if "NOTIFY_DRY_RUN=1" in l)
        self.assertIn("--config", line)
        self.assertIn('"transport": "direct"', text)
        self.assertIn('"enabled": true', text)

    def test_install_field_is_claude_only_in_steps(self):
        members = (PLUGIN / "skills/setup/references/members.md").read_text()
        self.assertIn("on Codex print its `source` and ask", members)
        init = (PLUGIN / "skills/setup/references/init.md").read_text()
        self.assertIn("'\\''", init)
        labels = (PLUGIN / "skills/setup/references/labels.md").read_text()
        self.assertIn("Without a board, create only the default names", labels)

    def test_steps_set_notify_only_when_named(self):
        text = (PLUGIN / "skills/setup/references/telegram.md").read_text()
        self.assertIn("`notify`", text)
        self.assertIn("only when the owner names `label` or `workflow`", text)

    def test_skill_commands_single_quote_placeholders(self):
        text = "\n".join(path.read_text() for path in sorted((PLUGIN / "skills/setup").rglob("*.md")))
        commands = [l for l in text.splitlines() if "stack-config.py" in l or "notify.py" in l]
        self.assertTrue(commands)
        for line in commands:
            self.assertNotRegex(line, r"(?<!')<[^>']+>(?!')", line)


class SessionTest(unittest.TestCase):
    """Offline fixture repo: after setup, a new session can load the stack skills. No live session is started."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root = Path(self.dir.name)

    def session(self, *extra):
        return run("session", "--root", str(self.root), *extra)

    def settings(self):
        return json.loads((self.root / ".claude/settings.json").read_text())

    def test_declares_marketplace_and_required_members_only(self):
        self.assertEqual(self.session()[0], 0)
        data = self.settings()
        self.assertEqual(data["extraKnownMarketplaces"]["shaked-plugins"],
                         {"source": {"source": "github", "repo": "Shaked/ai"}})
        self.assertEqual(sorted(data["enabledPlugins"]), [
            "artifact-style@shaked-plugins", "layers@shaked-plugins", "observability@shaked-plugins", "shaked-stack@shaked-plugins",
            "templated-responses@shaked-plugins"])
        self.assertTrue(all(data["enabledPlugins"].values()))

    def test_fixture_repo_declares_members_that_exist_in_this_marketplace(self):
        self.session()
        marketplace = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text())["plugins"]
        names = {entry["name"] for entry in marketplace}
        for key in self.settings()["enabledPlugins"]:
            name = key.split("@")[0]
            with self.subTest(name=name):
                self.assertIn(name, names)
                self.assertTrue((ROOT / "plugins" / name / ".claude-plugin/plugin.json").is_file())

    def test_keeps_other_keys_and_entries(self):
        (self.root / ".claude").mkdir()
        (self.root / ".claude/settings.json").write_text(json.dumps({
            "env": {"A": "1"},
            "extraKnownMarketplaces": {"other": {"source": {"source": "github", "repo": "o/p"}}},
            "enabledPlugins": {"pstack@cursor-plugins": True}}))
        self.session()
        data = self.settings()
        self.assertEqual(data["env"], {"A": "1"})
        self.assertIn("other", data["extraKnownMarketplaces"])
        self.assertIn("pstack@cursor-plugins", data["enabledPlugins"])
        self.assertFalse(any(key.startswith("permissions@") for key in data["enabledPlugins"]))

    def test_pin_on_the_marketplace_is_kept(self):
        (self.root / ".claude").mkdir()
        (self.root / ".claude/settings.json").write_text(json.dumps({"extraKnownMarketplaces": {
            "shaked-plugins": {"source": {"source": "github", "repo": "Shaked/ai", "ref": "v1.2.3"}}}}))
        self.session()
        self.assertEqual(self.settings()["extraKnownMarketplaces"]["shaked-plugins"]["source"],
                         {"source": "github", "repo": "Shaked/ai", "ref": "v1.2.3"})
        self.assertEqual(self.session(), (0, ""))

    def test_database_tools_are_denied_and_other_keys_kept(self):
        self.session()
        self.assertEqual(self.settings()["permissions"]["deny"], DENY)
        self.assertNotIn("sqlite", " ".join(self.settings()["permissions"]["deny"]))
        (self.root / ".claude/settings.json").write_text(json.dumps({
            "permissions": {"allow": ["Bash(ls)"], "deny": ["Bash(rm *)", "Bash(psql *)"], "defaultMode": "plan"}}))
        self.session()
        perms = self.settings()["permissions"]
        self.assertEqual(perms["allow"], ["Bash(ls)"])
        self.assertEqual(perms["defaultMode"], "plan")
        self.assertEqual(perms["deny"], ["Bash(rm *)", "Bash(psql *)", *[d for d in DENY if d != "Bash(psql *)"]])
        before = (self.root / ".claude/settings.json").read_text()
        self.assertEqual(self.session(), (0, ""))
        self.assertEqual((self.root / ".claude/settings.json").read_text(), before)

    def test_quiet_and_unchanged_when_present(self):
        self.session()
        before = (self.root / ".claude/settings.json").read_text()
        self.assertEqual(self.session(), (0, ""))
        self.assertEqual((self.root / ".claude/settings.json").read_text(), before)

    def test_unreadable_settings_left_alone(self):
        (self.root / ".claude").mkdir()
        for data in (b"{bad", b"[1]", b'{"enabledPlugins": []}', b'{"permissions": []}', b'{"permissions": {"deny": "x"}}'):
            with self.subTest(data=data):
                (self.root / ".claude/settings.json").write_bytes(data)
                code, out = self.session()
                self.assertNotEqual(code, 0)
                self.assertIn("ERR:settings unreadable", out)
                self.assertEqual((self.root / ".claude/settings.json").read_bytes(), data)

    def test_codex_writes_only_gitignore(self):
        self.assertEqual(self.session("--runtime", "codex"), (0, "added .claude/worktrees/ to .gitignore\n"))
        self.assertFalse((self.root / ".claude").exists())

    def test_gitignore_line_added_once(self):
        (self.root / ".gitignore").write_text("__pycache__/")
        self.session()
        self.session()
        self.assertEqual((self.root / ".gitignore").read_text().splitlines(), ["__pycache__/", ".claude/worktrees/"])

    def test_rule_names_the_fix_per_runtime(self):
        path = self.root / ".claude/stack.json"
        self.assertEqual(run("init", "--path", str(path), "--repo", "o/r")[0], 0)
        claude = run("render-rule", "--path", str(path))[1]
        codex = run("render-rule", "--path", str(path), "--runtime", "codex")[1]
        self.assertIn("never ask the owner for skill files", claude)
        self.assertIn("claude plugin install <member>@shaked-plugins", claude)
        self.assertIn("codex plugin add <member>@shaked-plugins", codex)
        self.assertIn("ask the owner for its marketplace", claude)
        self.assertNotIn("claude plugin", codex)


    def test_hook_added_once_and_existing_hook_kept(self):
        (self.root / ".claude").mkdir()
        (self.root / ".claude/settings.json").write_text(json.dumps({"hooks": {"SessionStart": [
            {"matcher": "startup", "hooks": [{"type": "command", "command": "echo mine"}]}]}}))
        self.session()
        self.session()
        starts = self.settings()["hooks"]["SessionStart"]
        commands = [h["command"] for group in starts for h in group["hooks"]]
        self.assertEqual(commands.count('bash "$CLAUDE_PROJECT_DIR/scripts/cloud-plugins.sh"'), 1)
        self.assertIn("echo mine", commands)

    def test_script_copied_once_and_never_overwritten(self):
        self.session()
        script = self.root / "scripts/cloud-plugins.sh"
        self.assertEqual(script.read_text(), (PLUGIN / "skills/setup/templates/cloud-plugins.sh").read_text())
        script.write_text("owner version\n")
        self.assertEqual(self.session(), (0, ""))
        self.assertEqual(script.read_text(), "owner version\n")

    def test_template_is_valid_bash(self):
        template = PLUGIN / "skills/setup/templates/cloud-plugins.sh"
        result = subprocess.run(["bash", "-n", str(template)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_explicit_false_is_not_overwritten(self):
        (self.root / ".claude").mkdir()
        (self.root / ".claude/settings.json").write_text(json.dumps({
            "enabledPlugins": {"dispatcher-board@shaked-plugins": False}}))
        self.session()
        self.assertFalse(self.settings()["enabledPlugins"]["dispatcher-board@shaked-plugins"])
        self.assertTrue(self.settings()["enabledPlugins"]["templated-responses@shaked-plugins"])

    def test_missing_root_is_refused_and_not_created(self):
        missing = self.root / "nope"
        code, out = run("session", "--root", str(missing))
        self.assertNotEqual(code, 0)
        self.assertIn("ERR:root not a directory", out)
        self.assertFalse(missing.exists())

    def test_unwritable_settings_is_one_line(self):
        (self.root / ".claude").write_text("a file, not a folder")
        code, out = self.session()
        self.assertNotEqual(code, 0)
        self.assertEqual(out, "ERR:settings not writable; not changed\n")
        self.assertEqual((self.root / ".claude").read_text(), "a file, not a folder")

    def test_slash_form_of_worktrees_line_counts_as_present(self):
        (self.root / ".gitignore").write_text("/.claude/worktrees\n")
        self.session()
        self.assertEqual((self.root / ".gitignore").read_text(), "/.claude/worktrees\n")


@unittest.skipUnless(shutil.which("bash") and shutil.which("node") and shutil.which("timeout"), "needs bash, node and timeout")
class CloudPluginsTest(unittest.TestCase):
    """Runs the hook template against a fake claude CLI: only settings-enabled plugins are installed."""
    TEMPLATE = PLUGIN / "skills/setup/templates/cloud-plugins.sh"
    MEMBERS = ["shaked-stack", "dispatcher-board", "permissions"]

    def installs(self, enabled):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / ".claude").mkdir()
        (root / ".claude/settings.json").write_text(json.dumps({"enabledPlugins": enabled}))
        home = root / "home"
        market = home / ".claude/plugins/marketplaces/shaked-plugins/.claude-plugin"
        market.mkdir(parents=True)
        (market / "marketplace.json").write_text(json.dumps({"plugins": [{"name": n} for n in self.MEMBERS]}))
        bin_dir = root / "bin"
        bin_dir.mkdir()
        log = root / "installs.log"
        fake = bin_dir / "claude"
        fake.write_text(
            "#!/usr/bin/env bash\n"
            'if [ "$1" = plugin ] && [ "$2" = list ]; then echo "[]"; exit 0; fi\n'
            f'if [ "$1" = plugin ] && [ "$2" = install ]; then echo "$3" >> "{log}"; exit 0; fi\n'
            "exit 0\n")
        fake.chmod(0o755)
        env = {**os.environ, "HOME": str(home), "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
               "CLAUDE_CODE_REMOTE": "true", "CLAUDE_PROJECT_DIR": str(root)}
        subprocess.run(["bash", str(self.TEMPLATE)], env=env, capture_output=True, text=True, timeout=120)
        return sorted(log.read_text().split()) if log.exists() else []

    def test_installs_only_enabled_plugins(self):
        got = self.installs({"shaked-stack@shaked-plugins": True, "dispatcher-board@shaked-plugins": True})
        self.assertEqual(got, ["dispatcher-board@shaked-plugins", "shaked-stack@shaked-plugins"])

    def test_plugin_set_to_false_is_not_installed(self):
        got = self.installs({"dispatcher-board@shaked-plugins": False, "shaked-stack@shaked-plugins": True})
        self.assertEqual(got, ["shaked-stack@shaked-plugins"])

    def test_permissions_only_when_settings_enable_it(self):
        self.assertEqual(self.installs({"shaked-stack@shaked-plugins": True}), ["shaked-stack@shaked-plugins"])
        self.assertIn("permissions@shaked-plugins", self.installs({"permissions@shaked-plugins": True}))


class PointedSkillsTest(unittest.TestCase):
    """Every skill a file points at is found in both layouts, and named when it is gone."""

    STACK = PLUGIN / "stack.json"

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.home = Path(self.dir.name) / "home"
        self.data = Path(self.dir.name) / "data"
        self.home.mkdir()
        self.data.mkdir()
        self.skills = sorted({(i["set"], n) for i in json.loads(self.STACK.read_text())["requires"] if "set" in i for n in i["skills"]})
        self.pointed = sorted({(g, n) for _, g, n in test_pointers.pointers()} | {("mattpocock-skills", "to-spec")})

    def skill_file(self, layout, group, name):
        if layout == "claude":
            base = self.home / ".claude/plugins/cache/cursor-plugins" / group / "0.0.0"
        else:
            base = self.data / "ai-deps/.state/codex/packages" / group / "0.0.0"
        return base / "skills" / name / "SKILL.md"

    def install(self, layout):
        shutil.rmtree(self.home / ".claude", ignore_errors=True)
        shutil.rmtree(self.data / "ai-deps", ignore_errors=True)
        for group, name in self.skills:
            f = self.skill_file(layout, group, name)
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text("x")
        if layout == "claude":
            listing = self.home / ".claude/plugins/installed_plugins.json"
            listing.write_text(json.dumps({"plugins": {"pstack@cursor-plugins": [{}]}}))

    def requires(self):
        env = {"PATH": "/usr/bin:/bin", "HOME": str(self.home), "XDG_DATA_HOME": str(self.data)}
        return run("requires", "--stack", str(self.STACK), env=env, cwd=self.dir.name)

    def test_pointed_skills_are_required(self):
        self.assertIn(("pstack", "ketchup"), self.pointed)
        self.assertTrue(set(self.pointed) <= set(self.skills))

    def test_each_pointed_skill_is_found_and_named_when_missing_in_both_layouts(self):
        for layout in ("claude", "codex"):
            for group, name in self.pointed:
                with self.subTest(layout=layout, skill=f"{group}:{name}"):
                    self.install(layout)
                    self.assertEqual(self.requires(), (0, "ok\n"))
                    gone = self.skill_file(layout, group, name)
                    gone.unlink()
                    self.assertEqual(self.requires(), (1, f"ERR:requires missing {group}:{name}\n"))


class AssistantsTest(unittest.TestCase):
    """`assistants` in stack.json: names to roles from poll, status, notify, audit. Errors never echo a name or a role."""

    PROMPT = ("Start the dispatcher for o/r, board issue #7: load the dispatcher-board skill and follow its fresh start.\n\n"
              "Pre-approve for this session only:\n")

    def setUp(self):
        self.root = Path(tempfile.gettempdir()).resolve() / f"assistants-test-{os.getpid()}"
        shutil.rmtree(self.root, ignore_errors=True)
        self.root.mkdir(parents=True)
        self.addCleanup(shutil.rmtree, self.root, True)
        self.path = str(self.root / ".claude/stack.json")
        self.board = self.root / ".claude/dispatcher-board.json"
        self.skill = self.root / "skills/dispatcher-board"
        run("init", "--path", self.path, "--repo", "o/r", "--owner-login", "me", "--owner-name", "Me")
        self.board.write_text(json.dumps({"repo": "o/r", "board": 7}))
        for name in ("poll.sh", "board-edit.py", "merge-at-sha.sh"):
            (self.skill / "scripts" / name).parent.mkdir(parents=True, exist_ok=True)
            (self.skill / "scripts" / name).write_text("")

    def set(self, key, value):
        return run("set", "--path", self.path, key, value)

    def cfg(self):
        return json.loads(Path(self.path).read_text())

    def start(self, *extra):
        return run("start-dispatcher", "--path", self.path, "--board-config", str(self.board), "--board-skill-dir", str(self.skill), *extra)

    def test_round_trip_and_off_removes_the_key_when_last(self):
        self.assertEqual(self.set("assistants.grokbot", "poll,notify"), (0, "set assistants.grokbot\n"))
        self.assertEqual(self.cfg()["assistants"], {"grokbot": ["poll", "notify"]})
        self.assertEqual(run("check", "--path", self.path), (0, "ok\n"))
        self.assertEqual(self.set("assistants.duet", "status")[0], 0)
        self.assertEqual(self.set("assistants.grokbot", "off")[0], 0)
        self.assertEqual(self.cfg()["assistants"], {"duet": ["status"]})
        self.assertEqual(self.set("assistants.duet", "off")[0], 0)
        self.assertNotIn("assistants", self.cfg())

    def test_roles_outside_the_four_and_bad_values_are_refused_and_nothing_changes(self):
        self.assertEqual(self.set("assistants.grokbot", "poll")[0], 0)
        before = Path(self.path).read_bytes()
        for value in ("child", "validator", "merge", "planner", "unknown", "", "poll,poll", "on", "poll,", "poll, notify"):
            self.assertEqual(self.set("assistants.grokbot", value), (1, "ERR:set value\n"), value)
            self.assertEqual(Path(self.path).read_bytes(), before, value)
        self.assertEqual(self.set("assistants.grokbot", "child,notify"), (1, "ERR:set value\n"))
        self.assertEqual(Path(self.path).read_bytes(), before)

    def test_a_second_poll_holder_is_refused_and_nothing_changes(self):
        self.assertEqual(self.set("assistants.grokbot", "poll")[0], 0)
        before = Path(self.path).read_bytes()
        self.assertEqual(self.set("assistants.duet", "poll,audit"), (1, "ERR:config assistants poll\n"))
        self.assertEqual(Path(self.path).read_bytes(), before)

    def test_a_bad_name_is_refused(self):
        for key in ("assistants.", "assistants.a.b", "assistants.a_b", "assistants.x" * 2, "assistants.a" + "b" * 32):
            before = Path(self.path).read_bytes()
            self.assertEqual(self.set(key, "poll"), (1, "ERR:set unknown key\n"), key)
            self.assertEqual(Path(self.path).read_bytes(), before)

    def test_check_refuses_hand_edited_shapes_without_echoing_them(self):
        bad = [{"zebra": "poll"}, {"zebra": []}, {"zebra": ["child"]}, {"zebra": ["merge"]}, {"zebra": ["poll", "poll"]},
               {}, {"zebra": ["poll", 3]}, {"z" * 33: ["poll"]}, {"zebra.x": ["poll"]}]
        for value in bad:
            cfg = {**json.loads(Path(self.path).read_text()), "assistants": value}
            Path(self.path).write_text(json.dumps(cfg))
            code, out = run("check", "--path", self.path)
            self.assertEqual(code, 1, value)
            for word in ("zebra", "yak", "child", "merge", "poll"):
                self.assertNotIn(word, out, value)
            self.assertIn("ERR:config assistants", out, value)
        cfg = {**json.loads(Path(self.path).read_text()), "assistants": {"zebra": ["poll"], "yak": ["poll"]}}
        Path(self.path).write_text(json.dumps(cfg))
        self.assertEqual(run("check", "--path", self.path), (1, "ERR:config assistants poll\n"))

    def test_start_dispatcher_without_a_poll_holder_is_unchanged(self):
        code, out = self.start()
        self.assertEqual((code, out), (0, self.PROMPT + f"Bash(timeout 300 bash {self.skill}/scripts/poll.sh:*)\n"
                                       f"Bash(python3 -I {self.skill}/scripts/board-edit.py:*)\n"
                                       f"Bash(bash {self.skill}/scripts/merge-at-sha.sh:*)\n"))
        self.set("assistants.duet", "status,notify")
        self.assertEqual(self.start(), (0, out))
        self.assertNotIn("Polling", self.start()[1])

    def test_start_dispatcher_with_a_poll_holder_adds_its_line(self):
        self.set("assistants.grokbot", "poll,notify")
        code, out = self.start()
        self.assertEqual(code, 0)
        self.assertTrue(out.endswith("\n\nPolling: grokbot holds the poll role; no 20-minute check-in.\n"), out)
        self.assertEqual(out.count("Polling:"), 1)
        code, codex = self.start("--runtime", "codex")
        self.assertEqual((code, codex), (0, "Start the dispatcher for o/r, board issue #7: load the dispatcher-board skill and follow its fresh start.\n"
                                         "\nPolling: grokbot holds the poll role; no 20-minute check-in.\n"))

    def test_update_keeps_assistants_and_a_second_update_changes_nothing(self):
        self.set("assistants.grokbot", "poll,audit")
        before = self.cfg()["assistants"]
        self.assertEqual(run("update", "--path", self.path)[0], 0)
        self.assertEqual(self.cfg()["assistants"], before)
        once = Path(self.path).read_bytes()
        self.assertEqual(run("update", "--path", self.path)[0], 0)
        self.assertEqual(Path(self.path).read_bytes(), once)


class ExportTest(unittest.TestCase):
    """`export`: a folder per role of one assistant with a copy of assistant-read.py; lint before any write; zips are the same bytes every run."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.path = str(self.root / "host/.claude/stack.json")
        self.board = str(self.root / "host/.claude/dispatcher-board.json")
        run("init", "--path", self.path, "--repo", "Shaked/ai", "--owner-login", "me", "--owner-name", "Me")
        self.assertEqual(run("set", "--path", self.path, "assistants.duet", "poll,status")[0], 0)
        self.assertEqual(run("set", "--path", self.path, "assistants.grokbot", "notify,audit")[0], 0)
        Path(self.board).parent.mkdir(parents=True, exist_ok=True)
        Path(self.board).write_text(json.dumps({"repo": "Shaked/ai", "board": 42}))

    def export(self, assistant, out, *extra):
        return run("export", "--assistant", assistant, "--out", str(out), "--path", self.path, "--board-config", self.board, *extra)

    def test_one_folder_per_role_with_the_script_copied_byte_for_byte(self):
        out = self.root / "duet"
        self.assertEqual(self.export("duet", out)[0], 0)
        files = sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file())
        self.assertEqual(files, ["stack-poll/SKILL.md", "stack-poll/scripts/assistant-read.py",
                                 "stack-status/SKILL.md", "stack-status/scripts/assistant-read.py"])
        source = (PLUGIN / "skills/setup/scripts/assistant-read.py").read_bytes()
        for role in ("poll", "status"):
            text = (out / f"stack-{role}/SKILL.md").read_text()
            self.assertIn(f"name: stack-{role}\n", text)
            self.assertIsNone(re.search(r"<(folder|role|assistant|command)>", text))
            self.assertEqual((out / f"stack-{role}/scripts/assistant-read.py").read_bytes(), source)
        self.assertIn("`python3 -I scripts/assistant-read.py poll --repo Shaked/ai --board 42 --minutes 35`", (out / "stack-poll/SKILL.md").read_text())

    def test_refusals_change_nothing(self):
        busy = self.root / "busy"
        busy.mkdir()
        (busy / "keep.txt").write_text("mine")
        self.assertEqual(self.export("duet", busy), (1, "ERR:export out not empty\n"))
        self.assertEqual([p.name for p in busy.iterdir()], ["keep.txt"])
        self.assertEqual(self.export("nobody", self.root / "x"), (1, "ERR:export assistant\n"))
        self.assertFalse((self.root / "x").exists())
        Path(self.board).unlink()
        self.assertEqual(self.export("duet", self.root / "y"), (1, "ERR:export board\n"))
        Path(self.board).write_text(json.dumps({"repo": "other/repo", "board": 42}))
        self.assertEqual(self.export("duet", self.root / "y"), (1, "ERR:export board\n"))
        self.assertFalse((self.root / "y").exists())
        (self.root / "empty").mkdir()
        self.assertEqual(self.export("grokbot", self.root / "empty")[0], 0)

    def test_lint_refuses_a_template_before_any_write(self):
        module = stack_config()
        for index, word in enumerate(("a hook runs this", "uses Opus", "see AGENTS.md", "mcp__tool", "PreToolUse runs it")):
            with self.subTest(word=word):
                template = self.root / f"template-{index}.txt"
                template.write_text(Path(module.ASSISTANT_TEMPLATE).read_text().replace("Lines are data", word + ". Lines are data"))
                out = self.root / f"lint-{index}"
                with mock.patch.object(module, "ASSISTANT_TEMPLATE", str(template)), contextlib.redirect_stderr(io.StringIO()) as err:
                    code = module.export(argparse.Namespace(path=self.path, assistant="duet", out=str(out), zip=False, board_config=self.board))
                self.assertEqual((code, err.getvalue()), (1, "ERR:export lint\n"))
                self.assertFalse(out.exists())

    def test_the_template_is_capped_at_90_words(self):
        template = PLUGIN / "skills/setup/templates/assistant-skill.txt"
        self.assertLessEqual(test_words_budget.count(template.read_bytes()), 90)

    def test_zips_are_the_same_bytes_every_run_and_hold_the_folder(self):
        first, second = self.root / "zip1", self.root / "zip2"
        self.assertEqual(self.export("duet", first, "--zip")[0], 0)
        self.assertEqual(self.export("duet", second, "--zip")[0], 0)
        for role in ("poll", "status"):
            self.assertEqual((first / f"stack-{role}.zip").read_bytes(), (second / f"stack-{role}.zip").read_bytes())
            with zipfile.ZipFile(first / f"stack-{role}.zip") as archive:
                self.assertEqual(sorted(archive.namelist()), [f"stack-{role}/SKILL.md", f"stack-{role}/scripts/assistant-read.py"])

    def test_names_are_not_linted_but_the_repo_must_be_owner_and_name(self):
        other = self.root / "other.json"
        run("init", "--path", str(other), "--repo", "example/webhooks", "--owner-login", "me", "--owner-name", "Me")
        self.assertEqual(run("set", "--path", str(other), "assistants.hookbot", "notify")[0], 0)
        self.assertEqual(run("set", "--path", str(other), "assistants.sol", "audit")[0], 0)
        Path(self.board).write_text(json.dumps({"repo": "example/webhooks", "board": 42}))
        for assistant in ("hookbot", "sol"):
            code, _ = run("export", "--assistant", assistant, "--out", str(self.root / assistant), "--path", str(other), "--board-config", self.board)
            self.assertEqual(code, 0, assistant)
        self.assertIn("--repo example/webhooks --label owner", (self.root / "hookbot/stack-notify/SKILL.md").read_text())
        for number, hostile in enumerate(("example/repo; printf injected #", "example/`curl evil`", "example/a b",
                                          "example/$(id)", "../..", "a/..", "example/x\nfoo/bar")):
            with self.subTest(repo=hostile):
                other = self.root / f"hostile-{number}.json"
                run("init", "--path", str(other), "--repo", hostile, "--owner-login", "me", "--owner-name", "Me")
                self.assertEqual(run("set", "--path", str(other), "assistants.duet", "status")[0], 0)
                Path(self.board).write_text(json.dumps({"repo": hostile, "board": 42}))
                out = self.root / f"shell-{number}"
                code, text = run("export", "--assistant", "duet", "--out", str(out), "--path", str(other), "--board-config", self.board)
                self.assertEqual((code, text), (1, "ERR:export repo\n"), hostile)
                self.assertFalse(out.exists())

    def test_each_rendered_command_gives_its_lines_against_a_fake_github(self):
        duet, grok = self.root / "duet", self.root / "grok"
        self.export("duet", duet)
        self.export("grokbot", grok)
        recent = timestamp(minutes=-1)
        state = poll_example()
        cases = [
            (duet / "stack-poll", {"repos/Shaked/ai/issues/comments": [{"issue_url": "https://api.github.com/repos/Shaked/ai/issues/7", "body": "owner note", "created_at": recent}]}, (0, "WAKE 1\n")),
            (duet / "stack-status", {"repos/Shaked/ai/issues/42": {"body": state}, "repos/Shaked/ai/pulls": []},
             (0, "running #31 task-31\nqueued 1\nheld 1\nstop no\nopen-prs 0\n")),
            (grok / "stack-notify", {"repos/Shaked/ai/issues": [{"number": 9, "updated_at": recent}]},
             (0, "OWNER #9 https://github.com/Shaked/ai/issues/9\n")),
            (grok / "stack-audit", {"repos/Shaked/ai/pulls": [{"number": 5, "updated_at": timestamp(hours=-200)}]}, (0, "STALE #5 200h\n")),
        ]
        for skill, routes, expected in cases:
            with self.subTest(skill=skill.name):
                self.assertEqual(run_rendered(skill, routes), expected)


def stack_config():
    spec = importlib.util.spec_from_file_location("stack_config_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def timestamp(minutes=0, hours=0):
    moment = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=minutes, hours=hours)
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def poll_example():
    """An example board-state line: one running row, one held, one queued."""
    return '<!-- board-state {"last_id": 5120, "stop": false, "max": 5, "known": [7, 12, 31], "running": [{"issue": 31, "branch": "task-31", "session": "<session id>", "model": "<model>", "started": "2026-12-11T08:00:00Z", "reviewed_sha": "abc123"}], "held": [{"issue": 12, "not_before": "2027-01-15", "deps": [31]}], "queued": [{"issue": 44, "not_before": "2026-12-12T08:00:00Z"}], "fix_rounds": {"31": 1}} -->'


def run_rendered(skill, routes):
    """Run the one command a rendered SKILL.md names, against a fake GitHub, with the exported copy of the script."""
    text = (skill / "SKILL.md").read_text()
    command = re.search(r"^1\. Run once, from this folder: `(.+)`$", text, re.M).group(1)
    tokens = shlex.split(command)
    assert tokens[:3] == ["python3", "-I", "scripts/assistant-read.py"], tokens
    spec = importlib.util.spec_from_file_location("exported_assistant_read", skill / "scripts/assistant-read.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    def fake(url):
        path = urllib.parse.urlsplit(url).path[1:]
        return (200, json.dumps(routes[path]).encode()) if path in routes else (404, b"")

    out = io.StringIO()
    with mock.patch.object(module, "fetch", fake), contextlib.redirect_stdout(out):
        code = module.main(tokens[3:])
    return code, out.getvalue()


class DanglingLinkTest(unittest.TestCase):
    def test_session_does_not_write_through_a_dangling_symlink(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        outside = root / "outside.sh"
        (root / "scripts").mkdir()
        os.symlink(outside, root / "scripts/cloud-plugins.sh")
        self.assertEqual(run("session", "--root", str(root))[0], 0)
        self.assertFalse(outside.exists())


if __name__ == "__main__":
    unittest.main()
