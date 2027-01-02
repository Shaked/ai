"""stack-config update, stackVersion and the behind line: migration, dry run, idempotence, hostile values, empty-repo host."""

import argparse
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "plugins/shaked-stack/skills/setup/scripts/stack-config.py"
STACK_VERSION = json.loads((ROOT / "plugins/shaked-stack/.claude-plugin/plugin.json").read_text())["version"]
TOKEN = "123456789:" + "a" * 30


def run(*args):
    p = subprocess.run([sys.executable, "-I", str(SCRIPT), *args], capture_output=True, text=True, timeout=60)
    return p.returncode, p.stdout + p.stderr


def load():
    spec = importlib.util.spec_from_file_location("stack_config_update_under_test", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class UpdateTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root = Path(self.dir.name)
        self.path = self.root / ".claude/stack.json"
        self.assertEqual(run("init", "--path", str(self.path), "--repo", "o/r", "--owner-login", "me", "--owner-name", "Me")[0], 0)

    def cfg(self):
        return json.loads(self.path.read_text())

    def write_cfg(self, cfg):
        self.path.write_text(json.dumps(cfg, indent=2))

    def update(self, *extra):
        return run("update", "--path", str(self.path), *extra)

    def old_host(self):
        """A host set up before stackVersion: no record, and two roles in the old string form."""
        cfg = self.cfg()
        cfg.pop("stackVersion")
        cfg["roles"]["poll"] = "small"
        cfg["roles"]["child"] = "medium"
        self.write_cfg(cfg)

    def test_init_records_every_member_version_and_check_is_quiet(self):
        recorded = self.cfg()["stackVersion"]
        self.assertEqual(recorded["shaked-stack"], STACK_VERSION)
        manifest = json.loads((ROOT / "plugins/dispatcher-board/.claude-plugin/plugin.json").read_text())
        self.assertEqual(recorded["dispatcher-board"], manifest["version"])
        self.assertEqual(run("check", "--path", str(self.path)), (0, "ok\n"))

    def test_old_host_is_refused_by_check_then_migrated_by_update(self):
        self.old_host()
        code, out = run("check", "--path", str(self.path))
        self.assertNotEqual(code, 0)
        self.assertIn("ERR:config roles.poll", out)
        code, out = self.update()
        self.assertEqual(code, 0, out)
        self.assertIn("migrated roles.poll", out)
        self.assertIn("migrated roles.child", out)
        cfg = self.cfg()
        self.assertEqual(cfg["roles"]["poll"], {"tier": "small", "effort": "low"})
        self.assertEqual(cfg["roles"]["child"], {"tier": "medium", "effort": "high", "fallback": "medium"})
        self.assertEqual(cfg["stackVersion"]["shaked-stack"], STACK_VERSION)
        self.assertEqual(run("check", "--path", str(self.path)), (0, "ok\n"))

    def test_update_prints_each_hosts_step_and_writes_rule_and_settings(self):
        self.old_host()
        code, out = self.update()
        self.assertEqual(code, 0, out)
        self.assertIn("shaked-stack 0.5.0\nHosts: run `setup update` once to record stackVersion", out)
        self.assertNotIn("dispatcher-board 0.6.0", out)
        self.assertIn("dispatcher-board 0.7.0\nHosts: nothing to do", out)
        self.assertTrue((self.root / ".claude/rules/stack-models.md").is_file())
        settings = json.loads((self.root / ".claude/settings.json").read_text())
        self.assertIs(settings["enabledPlugins"]["shaked-stack@shaked-plugins"], True)

    def test_existing_layers_choice_becomes_required_without_enabling_cleanup(self):
        self.write_cfg({**self.cfg(), "members": ["layers", "metrics"]})
        before = self.path.read_bytes()
        code, out = self.update("--dry-run")
        self.assertEqual(code, 0, out)
        self.assertIn("members.layers", out)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.update()[0], 0)
        self.assertEqual(self.cfg()["members"], ["metrics"])
        plugins = json.loads((self.root / ".claude/settings.json").read_text())["enabledPlugins"]
        self.assertTrue(plugins["layers@shaked-plugins"])
        self.assertTrue(plugins["metrics@shaked-plugins"])
        self.assertNotIn("ai-cleanup@shaked-plugins", plugins)
        self.assertEqual(run("check", "--path", str(self.path)), (0, "ok\n"))
        self.assertEqual(self.update(), (0, "up to date\n"))

    def test_repeated_layers_choice_is_still_invalid(self):
        self.write_cfg({**self.cfg(), "members": ["layers", "layers"]})
        self.assertEqual(self.update(), (1, "ERR:config members\n"))

    def test_cleanup_opt_in_works_without_a_layers_choice(self):
        self.assertEqual(run("set", "--path", str(self.path), "members.ai-cleanup", "on")[0], 0)
        self.assertEqual(self.update()[0], 0)
        plugins = json.loads((self.root / ".claude/settings.json").read_text())["enabledPlugins"]
        self.assertTrue(plugins["ai-cleanup@shaked-plugins"])
        self.assertTrue(plugins["layers@shaked-plugins"])

    def test_second_update_changes_nothing(self):
        self.old_host()
        self.update()
        before = {p: p.read_bytes() for p in (self.path, self.root / ".claude/rules/stack-models.md", self.root / ".claude/settings.json")}
        code, out = self.update()
        self.assertEqual((code, out.strip()), (0, "up to date"))
        self.assertEqual({p: p.read_bytes() for p in before}, before)

    def test_dry_run_changes_nothing(self):
        self.old_host()
        before = self.path.read_bytes()
        code, out = self.update("--dry-run")
        self.assertEqual(code, 0, out)
        self.assertIn("dry run: nothing written", out)
        self.assertIn("migrated roles.poll", out)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertFalse((self.root / ".claude").joinpath("rules").exists())
        self.assertFalse((self.root / ".claude/settings.json").exists())

    def test_codex_update_writes_only_the_codex_rule(self):
        code, out = self.update("--runtime", "codex")
        self.assertEqual(code, 0, out)
        self.assertTrue((self.root / ".agents/stack-models.md").is_file())
        self.assertFalse((self.root / ".claude/settings.json").exists())
        self.assertFalse((self.root / ".claude/rules/stack-models.md").exists())

    def test_codex_leaves_claude_settings_pending_until_claude_updates(self):
        self.write_cfg({**self.cfg(), "members": []})
        settings = self.root / ".claude/settings.json"
        settings.write_text('{"enabledPlugins": {}}')
        before = settings.read_bytes()
        for extra in (("--dry-run",), (), ()):
            code, out = self.update("--runtime", "codex", *extra)
            self.assertEqual(code, 0, out)
            self.assertIn("layers@shaked-plugins", out)
            self.assertEqual(settings.read_bytes(), before)
        self.assertEqual(self.update("--runtime", "claude")[0], 0)
        self.assertEqual(run("check", "--path", str(self.path)), (0, "ok\n"))
        self.assertEqual(self.update("--runtime", "codex"), (0, "up to date\n"))

    def test_enabled_not_chosen_is_an_owner_step_and_never_removed(self):
        cfg = self.cfg()
        cfg["members"] = []
        self.write_cfg(cfg)
        settings = self.root / ".claude/settings.json"
        settings.parent.mkdir(parents=True, exist_ok=True)
        settings.write_text(json.dumps({"enabledPlugins": {"metrics@shaked-plugins": True}}))
        step = "Hosts: on the owner's yes remove metrics@shaked-plugins from .claude/settings.json"
        code, out = self.update("--dry-run")
        self.assertEqual(code, 0, out)
        self.assertIn(step, out)
        self.assertNotIn("nothing to change", out)
        code, out = self.update()
        self.assertEqual(code, 0, out)
        self.assertIn(step, out)
        self.assertIs(json.loads(settings.read_text())["enabledPlugins"]["metrics@shaked-plugins"], True)

    def test_dry_run_reports_a_missing_model_rule_as_pending(self):
        code, out = self.update("--dry-run")
        self.assertEqual(code, 0, out)
        self.assertIn("would write model rule", out)
        self.assertNotIn("nothing to change", out)
        self.assertFalse((self.root / ".claude/rules/stack-models.md").exists())

    def test_update_refuses_a_bad_key_and_writes_nothing(self):
        cfg = self.cfg()
        cfg["extra"] = 1
        self.write_cfg(cfg)
        before = self.path.read_bytes()
        code, out = self.update()
        self.assertNotEqual(code, 0)
        self.assertIn("ERR:config unknown key", out)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertFalse((self.root / ".claude/settings.json").exists())

    def test_usage_error_never_echoes_the_typed_word(self):
        code, out = run("update", "--zzz" + TOKEN)
        self.assertEqual(code, 2)
        self.assertIn("ERR:usage", out)
        self.assertNotIn("aaaa", out)

    def test_recorded_secret_shaped_version_is_refused_then_replaced(self):
        cfg = self.cfg()
        cfg["stackVersion"] = {"shaked-stack": TOKEN, "x" * 20: "0.4.0"}
        self.write_cfg(cfg)
        code, out = run("check", "--path", str(self.path))
        self.assertNotEqual(code, 0)
        self.assertIn("ERR:config", out)
        self.assertNotIn("aaaa", out)
        code, out = self.update()
        self.assertEqual(code, 0, out)
        self.assertNotIn("aaaa", out)
        self.assertEqual(self.cfg()["stackVersion"]["shaked-stack"], STACK_VERSION)
        self.assertNotIn(TOKEN, self.path.read_text())

    def test_stack_version_must_be_a_version_string(self):
        for bad in ("0.4", "v0.4.0", "0.4.0\n\x1b[2J", 4, ["0.4.0"], {"shaked-stack": 5}):
            with self.subTest(bad=repr(bad)[:12]):
                cfg = self.cfg()
                cfg["stackVersion"] = bad
                self.write_cfg(cfg)
                self.assertIn("ERR:config stackVersion", run("check", "--path", str(self.path))[1])


class BehindTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name) / ".claude/stack.json"
        run("init", "--path", str(self.path), "--repo", "o/r")

    def set_recorded(self, version):
        cfg = json.loads(self.path.read_text())
        cfg["stackVersion"]["shaked-stack"] = version
        self.path.write_text(json.dumps(cfg))

    def test_no_line_when_current(self):
        self.set_recorded(STACK_VERSION)
        self.assertEqual(run("check", "--path", str(self.path)), (0, "ok\n"))


class FakePlugin:
    """A stack checkout in a temporary folder: only shaked-stack, with the changelog and version given."""

    def __init__(self, changelog, version="0.5.0"):
        self.dir = tempfile.TemporaryDirectory()
        self.root = Path(self.dir.name)
        plugin = self.root / "plugins/shaked-stack"
        (plugin / ".claude-plugin").mkdir(parents=True)
        (plugin / ".claude-plugin/plugin.json").write_text(json.dumps({"name": "shaked-stack", "version": version}))
        (plugin / "changelog.json").write_text(json.dumps(changelog))
        self.plugin = plugin
        self.host = self.root / "host/.claude/stack.json"
        self.host.parent.mkdir(parents=True)

    def close(self):
        self.dir.cleanup()


def row(version, hosts="nothing to do", **extra):
    return {"version": version, "summary": "s", "hosts": hosts, **extra}


class ChangelogRulesTest(unittest.TestCase):
    def setUp(self):
        self.mod = load()
        self.out, self.err = io.StringIO(), io.StringIO()

    def call(self, fake, fn, **kwargs):
        self.mod.HERE = str(fake.plugin)
        with contextlib.redirect_stdout(self.out), contextlib.redirect_stderr(self.err):
            return fn(argparse.Namespace(**kwargs))

    def init_host(self, fake, stack_version):
        cfg = self.mod.defaults(argparse.Namespace(repo="o/r", owner_login="me", owner_name="Me", footer="", telegram=False))
        cfg["stackVersion"] = stack_version
        fake.host.write_text(json.dumps(cfg))

    def test_behind_line_counts_versions_and_waiting_steps(self):
        rows = [row("1.0.0"), row("1.1.0", "enable x"), row("1.2.0"), row("1.3.0", "add y")]
        fake = FakePlugin({"versions": rows}, version="1.3.0")
        self.addCleanup(fake.close)
        self.init_host(fake, {"shaked-stack": "1.0.0"})
        self.assertEqual(self.call(fake, self.mod.check, path=str(fake.host)), 0)
        self.assertEqual(self.out.getvalue(), "ok\nbehind 3 versions, 2 steps waiting\n")

    def test_versions_compare_as_numbers(self):
        fake = FakePlugin({"versions": [row("0.9.0"), row("0.10.0", "run x")]}, version="0.10.0")
        self.init_host(fake, {"shaked-stack": "0.9.0"})
        self.call(fake, self.mod.check, path=str(fake.host))
        self.assertIn("behind 1 version, 1 step waiting", self.out.getvalue())
        fake.close()

    def test_host_with_no_record_starts_after_the_first_entry(self):
        fake = FakePlugin({"versions": [row("0.4.0"), row("0.5.0", "run y")]})
        cfg = self.mod.defaults(argparse.Namespace(repo="o/r", owner_login="", owner_name="", footer="", telegram=False))
        cfg.pop("stackVersion")
        fake.host.write_text(json.dumps(cfg))
        self.mod.HERE = str(fake.plugin)
        rows, err = self.mod.steps(cfg)
        self.assertIsNone(err)
        self.assertEqual([r[1] for r in rows], ["0.5.0"])
        fake.close()

    def test_control_characters_in_hosts_text_are_replaced(self):
        fake = FakePlugin({"versions": [row("0.4.0"), row("0.5.0", "run\x1b[2J now\r")]})
        self.init_host(fake, {"shaked-stack": "0.4.0"})
        self.call(fake, self.mod.update, path=str(fake.host), runtime="claude", dry_run=True)
        text = self.out.getvalue()
        self.assertIn("Hosts: run", text)
        self.assertNotIn("\x1b", text)
        self.assertNotIn("\r", text)
        fake.close()

    def test_broken_changelog_stops_update_and_writes_nothing(self):
        for bad in ([row("0.5.0", "")], [row("0.5.0"), row("0.4.0")], [row("0.5.0", extra=1)], [row("0.5.0", delete=["../x"])], "nope"):
            with self.subTest(bad=repr(bad)[:20]):
                fake = FakePlugin({"versions": bad})
                self.init_host(fake, {"shaked-stack": "0.4.0"})
                before = fake.host.read_bytes()
                self.out, self.err = io.StringIO(), io.StringIO()
                code = self.call(fake, self.mod.update, path=str(fake.host), runtime="claude", dry_run=False)
                self.assertEqual(code, 1)
                self.assertIn("ERR:changelog shaked-stack", self.err.getvalue())
                self.assertEqual(fake.host.read_bytes(), before)
                fake.close()

    def test_delete_lists_only_host_files_that_exist(self):
        fake = FakePlugin({"versions": [row("0.4.0"), row("0.5.0", "swap it", delete=["scripts/old.sh", "scripts/x.sh"])]})
        self.init_host(fake, {"shaked-stack": "0.4.0"})
        host_root = fake.host.parent.parent
        (host_root / "scripts").mkdir()
        (host_root / "scripts/old.sh").write_text("x")
        self.call(fake, self.mod.update, path=str(fake.host), runtime="claude", dry_run=True)
        self.assertIn("Hosts: delete scripts/old.sh", self.out.getvalue())
        self.assertNotIn("x.sh", self.out.getvalue())
        self.assertTrue((host_root / "scripts/old.sh").exists())
        fake.close()


class EmptyRepositoryTest(unittest.TestCase):
    def test_setup_on_an_empty_repository_gives_a_working_host_in_one_session(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / ".claude/stack.json"
            self.assertEqual(run("init", "--path", str(path), "--repo", "o/r", "--owner-login", "me", "--owner-name", "Me")[0], 0)
            self.assertEqual(run("session", "--root", str(root))[0], 0)
            self.assertEqual(run("check", "--path", str(path)), (0, "ok\n"))
            self.assertTrue((root / "scripts/cloud-plugins.sh").is_file())
            self.assertEqual(run("update", "--path", str(path))[0], 0)
            code, out = run("update", "--path", str(path))
            self.assertEqual((code, out.strip()), (0, "up to date"))
            settings = json.loads((root / ".claude/settings.json").read_text())
            self.assertIs(settings["enabledPlugins"]["observability@shaked-plugins"], True)
            self.assertNotIn("dispatcher-board@shaked-plugins", settings["enabledPlugins"])


if __name__ == "__main__":
    unittest.main()
