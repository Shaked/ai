"""The recorded animation of docs/layers/index.html is as new as the page."""

import hashlib
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
LAYERS = ROOT / "docs/layers"
GIFS = ("layers-light.gif", "layers-dark.gif")


def page_hash(path=LAYERS / "index.html"):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stale(recorded, current):
    return recorded.get("sha256") != current


class LayersAnimationTest(unittest.TestCase):
    def test_recording_is_of_the_current_page(self):
        recorded = json.loads((LAYERS / "animation.json").read_text())
        self.assertFalse(
            stale(recorded, page_hash()),
            "docs/layers/index.html changed after the last recording: run `node docs/layers/record.mjs`, "
            "then update the artifact (see .claude/skills/layers-page/SKILL.md)",
        )

    def test_a_changed_page_is_stale(self):
        self.assertTrue(stale({"sha256": page_hash()}, hashlib.sha256(b"another page").hexdigest()))
        self.assertTrue(stale({}, page_hash()))

    def test_both_recordings_are_gifs(self):
        for name in GIFS:
            self.assertEqual((LAYERS / name).read_bytes()[:6], b"GIF89a", name)

    def test_the_readmes_show_both_recordings(self):
        for readme, prefix in ((ROOT / "README.md", "docs/layers/"), (LAYERS / "README.md", "")):
            text = readme.read_text()
            for name in GIFS:
                self.assertIn(f'"{prefix}{name}"', text, f"{readme.name} does not show {name}")


if __name__ == "__main__":
    unittest.main()
