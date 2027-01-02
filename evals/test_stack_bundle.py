import json
from pathlib import Path
import sys
import subprocess
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import install
import stack_bundle


class StackBundleTest(unittest.TestCase):
    def setUp(self):
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(mock.patch.object(install, "DATA", self.data))

    def test_generated_packages_match_source_entries_and_keep_resources(self):
        expected = {"shaked-stack:" + path.parent.name for path in (ROOT / "plugins").glob("*/skills/*/SKILL.md")
                    if path.parent.name != "dispatcher-board"}
        expected.update("shaked-stack:" + path.stem for path in (ROOT / "plugins").glob("*/commands/*.md"))
        for runtime in ("claude", "codex", "grok"):
            with self.subTest(runtime=runtime):
                for _ in range(2):
                    install.build(runtime, "shaked-stack", "dispatcher-board", "fixture")
                root = self.data / runtime / "packages/fixture/shaked-stack"
                index = json.loads((root / "skill-index.json").read_text())
                self.assertEqual(set(index), expected)
                self.assertFalse((root / "hooks").exists())
                self.assertTrue((root / "fixtures/conformance.json").is_file())
                self.assertTrue((root / "examples/notify-labels.yml").is_file())
                self.assertTrue((root / "scripts/metrics-config.py").is_file())
                for name, path in index.items():
                    text = (root / path).read_text()
                    if runtime == "grok":
                        self.assertIn(f"name: {name.replace(':', '-')}\n", text)
                        self.assertIn(f"[{name}]({path})", (root / "SKILLS.md").read_text())
                review = root / index["shaked-stack:review-capabilities"]
                if runtime == "claude":
                    self.assertIn("$ARGUMENTS", review.read_text())
                else:
                    self.assertNotIn("$ARGUMENTS", review.read_text())
                    if runtime == "codex":
                        self.assertIn("allow_implicit_invocation: false", (review.parent / "agents/openai.yaml").read_text())

    def test_setup_records_only_the_release_from_installed_versions(self):
        revision = "0123456789abcdef"
        install.build("claude", "shaked-stack", "dispatcher-board", revision)
        root = self.data / "claude/packages" / revision / "shaked-stack"
        script = root / "skills/setup/scripts/stack-config.py"
        manifest = root / ".claude-plugin/plugin.json"
        metadata = json.loads(manifest.read_text())
        release = metadata["version"].split("+")[0]
        self.assertEqual(metadata["version"], release + "+stack." + revision)
        for suffix in ("stack", "ai-deps"):
            with self.subTest(suffix=suffix):
                metadata["version"] = f"{release}+{suffix}.{revision}"
                manifest.write_text(json.dumps(metadata))
                config = self.data / suffix / ".claude/stack.json"
                command = [sys.executable, "-I", script]
                subprocess.run([*command, "init", "--path", config, "--repo", "o/r"], check=True, capture_output=True)
                self.assertEqual(json.loads(config.read_text())["stackVersion"]["shaked-stack"], release)
                before = config.read_bytes()
                result = subprocess.run([*command, "update", "--path", config, "--dry-run"],
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(config.read_bytes(), before)

    def test_duplicate_entries_fail_before_publication(self):
        member = ROOT / "plugins/ai-cleanup"
        with self.assertRaisesRegex(ValueError, "duplicate stack entry"):
            stack_bundle.assemble(self.data, [(member, ""), (member, "")], "codex")

    def test_protect_unrelated_marketplace(self):
        listing = {"marketplaces": [{"name": "shaked-plugins", "root": "/other",
                                     "marketplaceSource": {"source": "elsewhere"}}]}
        with mock.patch.object(install, "plugin", return_value=json.dumps(listing)) as plugin:
            with self.assertRaisesRegex(ValueError, "unrelated"):
                install.register("codex", self.data)
            plugin.assert_called_once_with("codex", "marketplace", "list", "--json")

    def test_root_files_and_commands_survive_assembly(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            member = base / "member"
            member.mkdir()
            (member / "LICENSE").write_text("Member license")
            (member / "config.json").write_text("{}")
            (member / "plugin.json").write_text("Member metadata")
            for runtime in ("claude", "codex", "grok"):
                with self.subTest(runtime=runtime):
                    root = base / runtime
                    for name in (".claude-plugin", ".codex-plugin"):
                        (root / name).mkdir(parents=True)
                        (root / name / "plugin.json").write_text('{"name":"shaked-stack"}')
                    setup = root / "skills/setup"
                    setup.mkdir(parents=True)
                    (setup / "SKILL.md").write_text("---\nname: setup\ndescription: Setup.\n---\nSetup.\n")
                    (root / "commands").mkdir()
                    (root / "commands/review.md").write_text("---\ndescription: Review.\n---\nReview $ARGUMENTS.\n")
                    index = stack_bundle.assemble(root, [(root, ""), (member, "")], runtime)
                    self.assertEqual((root / "LICENSE").read_text(), "Member license")
                    self.assertEqual((root / "config.json").read_text(), "{}")
                    self.assertEqual((root / "plugin.json").exists(), runtime == "grok")
                    path = "commands/review.md" if runtime == "claude" else "skills/review/SKILL.md"
                    self.assertEqual(index["shaked-stack:review"], path)
                    self.assertEqual("$ARGUMENTS" in (root / path).read_text(), runtime == "claude")
                    with self.assertRaisesRegex(ValueError, "Conflicting support file"):
                        stack_bundle.copy_resources(member, root)
