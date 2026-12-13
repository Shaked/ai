"""Offline checks for the part (b) polish: title case, plain caption length, trailing-dot hosts."""

import importlib.util
from pathlib import Path
import sys
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "plugins" / "telegram-updates" / "skills" / "telegram-updates" / "scripts"
spec = importlib.util.spec_from_file_location("notify", SCRIPTS / "notify.py")
notify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(notify)
msg = sys.modules["message"]
telegram = sys.modules["channels.telegram"]


class Polish(unittest.TestCase):
    def test_a_title_starting_like_a_commit_id_is_capitalised(self):
        self.assertEqual(msg.clean_title("defaced the cache"), "Defaced the cache")
        self.assertEqual(msg.clean_title("effaced old rows"), "Effaced old rows")

    def test_a_plain_caption_is_measured_as_it_is(self):
        text = "<a>" * 400  # 1200 characters of plain text, none visible as markup
        self.assertEqual(telegram.cut_caption(text), text)
        self.assertEqual(telegram.cut_caption(text, True), "…")

    def test_a_trailing_dot_host_is_refused(self):
        self.assertIsNone(msg.https_host("https://example.com./"))
        self.assertEqual(msg.https_host("https://example.com/"), "example.com")


if __name__ == "__main__":
    unittest.main()
