"""Owner-reply lint: the three bad examples fail, their rewrites pass."""

import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "plugins/templated-responses/skills/templated-responses/scripts/reply_lint.py"
SPEC = importlib.util.spec_from_file_location("reply_lint", SCRIPT)
reply_lint = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(reply_lint)
lint = reply_lint.lint

# The owner's complaint: bare references, no links, long replies, template order.
BAD_BARE_REFERENCE = "Ticket 26 requires your approval.\n"
BAD_LONG_NO_LINKS = (
    "Nothing needed from you.\n\nHere is the whole story. "
    + "The release went out after several careful checks. " * 16 + "\n"
)
BAD_TEMPLATE_ORDER = "TLDR: the build passed.\n\nNext:\n1. Publish the release.\n2. Verify the registry.\n"

GOOD_APPROVAL = (
    "What you need to do\n"
    "1. Approve ticket 26 (release signing) in the [Signing dashboard](https://signing.example.com/requests/26).\n"
    "\n"
    "- Build and checksum: checked\n"
    "- Publish to the registry: paused for approval, not checked\n"
    "\n"
    "[Details](https://example.com/reports/release-2.4.0)\n"
)
GOOD_NOTHING_NEEDED = (
    "Nothing needed from you.\n"
    "\n"
    "- Removed two obsolete redirects: checked\n"
    "- 24 routing checks: checked\n"
    "\n"
    "[Change](/repo/config/routes.yml)\n"
)
GOOD_DETAILS = (
    "What you need to do\n"
    "1. Fix validation in the [export command](https://example.com/export), then rerun it.\n"
    "\n"
    "- Observed panic on 2026-02-30: checked\n"
    "- Desired validation message: not checked\n"
    "\n"
    "<details>\n"
    "<summary>How to reproduce</summary>\n"
    "\n"
    "```bash\n"
    "docker compose exec api ./bin/export --date 2026-02-30\n"
    "```\n"
    "</details>\n"
)


class BadExamples(unittest.TestCase):
    def test_bare_reference_fails(self):
        problems = lint(BAD_BARE_REFERENCE)
        self.assertTrue(any("What you need to do" in p for p in problems), problems)
        self.assertTrue(any("name it in words: Ticket 26" in p for p in problems), problems)

    def test_long_reply_without_links_fails(self):
        problems = lint(BAD_LONG_NO_LINKS)
        self.assertTrue(any("words above Details" in p for p in problems), problems)
        self.assertTrue(any("no checked label or link" in p for p in problems), problems)

    def test_template_order_fails(self):
        problems = lint(BAD_TEMPLATE_ORDER)
        self.assertTrue(any("open with" in p for p in problems), problems)


class GoodRewrites(unittest.TestCase):
    def test_rewrites_pass(self):
        for text in (GOOD_APPROVAL, GOOD_NOTHING_NEEDED, GOOD_DETAILS):
            with self.subTest(text=text[:30]):
                self.assertEqual(lint(text), [])


class Shape(unittest.TestCase):
    def test_step_without_link_fails(self):
        text = "What you need to do\n1. Approve the request in the dashboard.\n\n- Done: checked\n"
        self.assertTrue(any("step has no link" in p for p in lint(text)))

    def test_no_steps_fails(self):
        self.assertTrue(any("no numbered steps" in p for p in lint("What you need to do\n\n- Done: checked\n")))

    def test_fourth_checked_line_fails(self):
        text = GOOD_NOTHING_NEEDED.replace("[Change]", "- Extra: checked\n- Extra two: checked\n[Change]")
        self.assertTrue(any("more than 3 what-happened" in p for p in lint(text)))

    def test_empty_reply_fails(self):
        self.assertTrue(lint("\n  \n"))


class Naming(unittest.TestCase):
    def test_bare_hash_number_fails_and_named_passes(self):
        self.assertTrue(any("#12" in p for p in lint("Nothing needed from you.\n\n- See #12: checked\n")))
        self.assertEqual(lint("Nothing needed from you.\n\n- See #12 (tool text wording): checked\n"), [])

    def test_label_inside_link_with_words_passes(self):
        text = "Nothing needed from you.\n\n- Shipped: checked\n\n[release signing request SIG-184](https://x.example/184)\n"
        self.assertEqual(lint(text), [])

    def test_label_inside_one_word_link_fails(self):
        text = "Nothing needed from you.\n\n- Shipped: checked\n\n[SIG-184](https://x.example/184)\n"
        self.assertTrue(any("SIG-184" in p for p in lint(text)))

    def test_label_in_link_destination_is_not_checked(self):
        text = "Nothing needed from you.\n\n- Shipped: checked\n\n[export validation](https://issues.example.com/EXPORT-27)\n"
        self.assertEqual(lint(text), [])
        text = "Nothing needed from you.\n\n- Shipped: checked\n\n[release notes](https://example.com/#12)\n"
        self.assertEqual(lint(text), [])

    def test_tilde_fence_is_skipped(self):
        text = GOOD_DETAILS.replace("docker compose", "#12\ndocker compose").replace("```bash", "~~~bash").replace("```\n", "~~~\n")
        self.assertEqual(lint(text), [])

    def test_checked_label_must_end_the_line(self):
        self.assertTrue(any("no checked label" in p for p in lint("Nothing needed from you.\n\n- Built and checked the lint\n")))

    def test_fenced_code_is_not_named_checked(self):
        text = GOOD_DETAILS.replace("docker compose", "#12\ndocker compose")
        self.assertEqual(lint(text), [])
        self.assertTrue(any("#12" in p for p in lint(text.replace("```bash", "bash").replace("```\n", "\n"))))


class Length(unittest.TestCase):
    def test_limit_counts_words_above_details(self):
        filler = " ".join(["word"] * 10)
        text = f"Nothing needed from you.\n\n- {filler}: checked\n"
        self.assertEqual(lint(text, limit=50), [])
        self.assertTrue(any("words above Details" in p for p in lint(text, limit=5)))

    def test_details_block_is_not_counted(self):
        long_details = " ".join(["word"] * 500)
        text = f"Nothing needed from you.\n\n- Shipped: checked\n\n<details>\n{long_details}\n</details>\n"
        self.assertEqual(lint(text, limit=10), [])

    def test_host_config_sets_the_limits(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".claude").mkdir()
            (root / ".claude/stack.json").write_text(json.dumps({"reply": {"max_words": 80, "max_lines": 2}}))
            self.assertEqual(reply_lint.setting("max_words", 120, 20, 400, root), 80)
            self.assertEqual(reply_lint.setting("max_lines", 3, 1, 400, root), 2)
            (root / ".claude/stack.json").write_text(json.dumps({"reply": {"max_words": 1e400}}))
            self.assertEqual(reply_lint.setting("max_words", 120, 20, 400, root), 120)
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(reply_lint.setting("max_words", 120, 20, 400, Path(tmp)), 120)
            self.assertEqual(reply_lint.setting("max_lines", 3, 1, 400, Path(tmp)), 3)

    def test_max_lines_limit_is_used(self):
        text = "What you need to do\n1. Do [it](https://x.example/1).\n\n- One: checked\n- Two: not checked\n"
        self.assertEqual(lint(text), [])
        self.assertTrue(any("more than 1 what-happened" in p for p in lint(text, lines=1)))


SHAPE = "Nothing needed from you.\n\n- Shipped: checked\n"
ASK = "Delete the 2025 backups, which cannot be undone?\n- Yes: they are deleted on Friday.\n- No: they stay and cost $4 a month.\n"


class QuestionInBody(unittest.TestCase):
    def test_a_question_in_the_reply_fails(self):
        for text in (SHAPE + "\nShould I delete the old backups?\n",
                     "What you need to do\n1. Decide whether to keep [backups](https://x.example/b)?\n\n- Done: checked\n"):
            with self.subTest(text=text[-30:]):
                self.assertTrue(any(p.startswith("question-in-body") for p in lint(text)), lint(text))

    def test_two_embedded_questions_fail_twice(self):
        text = SHAPE + "\nKeep 30 or 90 days of exports?\nUpgrade the storage tier?\n"
        self.assertEqual(sum(p.startswith("question-in-body") for p in lint(text)), 2)

    def test_question_marks_that_do_not_ask_pass(self):
        text = ("Nothing needed from you.\n\n- Shipped: checked\n\n[search](https://x.example/q?a=1) and `a ? b : c`\n\n"
                "<details>\n```sh\ngrep -E 'a?' file\n```\n</details>\n")
        self.assertEqual(lint(text), [])

    def test_a_lone_question_passes_where_there_is_no_question_tool(self):
        for surface in ("github", "telegram", "ask"):
            self.assertEqual(lint(ASK, surface=surface), [], surface)
        self.assertEqual(lint(ASK + "\n---\n_Generated by [Claude Code](https://claude.ai/code)_\n", surface="github"), [])

    def test_a_lone_question_fails_in_chat(self):
        self.assertTrue(any(p.startswith("question-in-body") for p in lint(ASK)))

    def test_a_question_message_holds_nothing_else(self):
        for extra in ("Shipped: checked\n", "- Or keep them for a year?\n", "[Details](https://x.example/d)\n"):
            with self.subTest(extra=extra):
                self.assertTrue(lint(ASK + extra, surface="github"))
        self.assertTrue(any("over 5 words" in p for p in lint(ASK, limit=5, surface="ask")))

    def test_a_lone_question_still_names_things_in_words(self):
        for text, label in (("Merge #12?\n- Yes: merged.\n- No: closed.\n", "#12"),
                            ("Approve ticket 26?\n- Yes: it ships.\n- No: it waits.\n", "ticket 26")):
            for surface in ("github", "telegram", "ask"):
                self.assertIn(f"name it in words: {label}", lint(text, surface=surface))

    def test_a_question_in_link_text_is_not_asked(self):
        text = "What you need to do\n1. Approve [Should we drop the v1 API?](https://x.example/1) by merging it.\n\n- Done: checked\n"
        self.assertEqual(lint(text), [])

    def test_two_questions_on_the_opening_line_fail(self):
        text = "Delete the backups? Upgrade the plan?\n- Yes: do both.\n- No: do neither.\n"
        for surface in ("github", "telegram", "ask"):
            self.assertTrue(lint(text, surface=surface), surface)

    def test_telegram_code_keeps_its_question_marks(self):
        text = "Nothing needed from you.\n\n- Tried <code>a ? b : c</code>: checked\n"
        self.assertEqual(lint(text, surface="telegram"), [])
        pre = "Nothing needed from you.\n\n- Ran it: checked\n\n<details>\n<pre><code>grep -E 'a? b'\n\nsed 's/x?/y/'</code></pre>\n</details>\n"
        self.assertEqual(lint(pre, surface="telegram"), [])
        self.assertTrue(lint(text.replace("<code>", "").replace("</code>", ""), surface="telegram"))


if __name__ == "__main__":
    unittest.main()
