import json
from pathlib import Path
import sys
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
