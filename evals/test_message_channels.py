"""Checks for the channel list and the Slack and WhatsApp stubs of telegram-updates. Offline; nothing is sent."""

import json
from pathlib import Path
import sys
import unittest

PLUGIN = Path(__file__).resolve().parents[1] / "plugins" / "telegram-updates"
SKILL = PLUGIN / "skills" / "telegram-updates"
FIXTURES = PLUGIN / "fixtures"
sys.path.insert(0, str(SKILL / "scripts"))
import channels  # noqa: E402

STUBS = ("slack", "whatsapp")


class Names(unittest.TestCase):
    def test_the_channel_list(self):
        self.assertEqual(channels.NAMES, ("telegram", "slack", "whatsapp"))

    def test_every_channel_has_render_and_send(self):
        for name in channels.NAMES:
            with self.subTest(channel=name):
                module = channels.get(name)
                self.assertTrue(callable(getattr(module, "render", None)))
                self.assertTrue(callable(getattr(module, "send", None)))

    def test_an_unknown_name_is_refused(self):
        with self.assertRaises(KeyError):
            channels.get("sms")


class Stubs(unittest.TestCase):
    def test_render_and_send_raise_not_implemented(self):
        for name in STUBS:
            module = channels.get(name)
            with self.subTest(channel=name):
                with self.assertRaisesRegex(NotImplementedError, f"^{name} channel: not implemented$"):
                    module.render({}, {})
                with self.assertRaisesRegex(NotImplementedError, f"^{name} channel: not implemented$"):
                    module.send({}, None, None, False)

    def test_each_stub_names_what_it_needs(self):
        for name in STUBS:
            with self.subTest(channel=name):
                source = (SKILL / "scripts" / "channels" / f"{name}.py").read_text()
                self.assertRegex(source, r"(?m)^# TODO: needs its secret variable NAMES\b.*\bsend primitive in notify\.py")

    def test_notify_does_not_use_a_stub(self):
        source = (SKILL / "scripts" / "notify.py").read_text()
        for name in STUBS:
            with self.subTest(channel=name):
                self.assertNotIn(f"channels.{name}", source)
                self.assertNotIn(f"channels import {name}", source)


class HygieneList(unittest.TestCase):
    def test_a_new_module_is_caught_by_the_hygiene_list(self):
        # The same walk as test_message_render.Hygiene.FILES: a sixth module in scripts/ fails here and there.
        names = sorted(p.name for p in (SKILL / "scripts").rglob("*.py") if p.name not in ("notify.py", "needs_you.py"))
        self.assertEqual(names, ["__init__.py", "message.py", "slack.py", "telegram.py", "whatsapp.py"])


class Examples(unittest.TestCase):
    def test_one_example_per_stub(self):
        found = sorted(p.stem for p in (FIXTURES / "channels").glob("*.json"))
        self.assertEqual(found, sorted(STUBS))

    def test_each_example_matches_the_telegram_text(self):
        for name in STUBS:
            with self.subTest(channel=name):
                data = json.loads((FIXTURES / "channels" / f"{name}.json").read_text())
                self.assertEqual(sorted(data), ["message", "text"])
                self.assertEqual(data["message"], "deploy-health-ok")
                message = FIXTURES / "messages" / f"{data['message']}.json"
                self.assertTrue(message.is_file())
                plain = json.loads(message.read_text())["text"]["plain"]
                self.assertEqual(len(data["text"].split("\n")), len(plain.split("\n")))
                self.assertNotIn("<a", data["text"])
                self.assertNotIn("<b>", data["text"])


if __name__ == "__main__":
    unittest.main()
