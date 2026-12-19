"""Owner-reply lint: the three bad examples fail, their rewrites pass."""

import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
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
        shown = GOOD_DETAILS.replace("<details>\n", "```bash\n#12 docker compose up\n```\n\n<details>\n")
        self.assertFalse(any("name it in words" in p for p in lint(shown)))
        unfenced = shown.replace("```bash\n#12", "bash\n#12").replace("up\n```\n", "up\n\n")
        self.assertTrue(any("name it in words: #12" in p for p in lint(unfenced)))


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
                self.assertIn(f"plain-name: name it in words: {label}", lint(text, surface=surface))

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


FIXTURES = ROOT / "evals/templated-responses/fixtures"
RULES = ("internal-id", "no-news", "in-progress-not-checked", "repeat-line", "status-60",
         "nothing-needed", "checks-link", "quote-link")
LONG = "Nothing needed from you.\n\n- " + " ".join(["word"] * 70) + ": checked\n"


def rule_options(rule):
    if rule == "repeat-line":
        return {"previous": (FIXTURES / rule / "previous.md").read_text()}
    return {"status": True} if rule == "status-60" else {}


class RuleFixtures(unittest.TestCase):
    def test_each_rule_has_a_failing_and_a_passing_reply(self):
        for rule in RULES:
            with self.subTest(rule=rule):
                options = rule_options(rule)
                failing = (FIXTURES / rule / "fail.md").read_text()
                passing = (FIXTURES / rule / "pass.md").read_text()
                self.assertTrue(any(p.startswith(rule + ":") for p in lint(failing, **options)), rule)
                self.assertEqual(lint(passing, **options), [])


class InternalIds(unittest.TestCase):
    def test_session_trigger_and_task_ids_fail(self):
        for token in ("session_01AbCdEf123456", "trig_01AbCdEf1234", "task_4821", "bash-9f8e7d6c"):
            with self.subTest(token=token):
                text = f"Nothing needed from you.\n\n- Ran it: checked\n- Run {token}: checked\n"
                problems = lint(text)
                self.assertTrue(any(p.startswith("internal-id") for p in problems), problems)
                self.assertFalse(any(token in p for p in problems))

    def test_an_id_inside_a_link_target_passes_and_a_bare_id_fails(self):
        text = "Nothing needed from you.\n\n- The [review session for the hook fix](https://claude.ai/code/session_01AbCd123456) approved it: checked\n"
        self.assertEqual(lint(text), [])
        bare = "Nothing needed from you.\n\n- The review session_01AbCd123456 approved it: checked\n"
        self.assertTrue(any(p.startswith("internal-id") for p in lint(bare)))
        self.assertEqual(lint("Nothing needed from you.\n\n- Shipped: checked\n\n[Claude Code](https://claude.ai/code)\n"), [])

    def test_task_names_with_words_pass(self):
        self.assertEqual(lint("Nothing needed from you.\n\n- Ran task-janitor and task-128: checked\n"), [])


class NoNews(unittest.TestCase):
    def test_no_news_phrases_fail(self):
        for phrase in ("no change", "no changes", "still running", "nothing new"):
            with self.subTest(phrase=phrase):
                text = f"Nothing needed from you.\n\n- Deploy: {phrase}, checked\n"
                self.assertTrue(any(p.startswith("no-news") for p in lint(text)))

    def test_news_in_link_text_quotes_or_code_is_not_news(self):
        for fragment in ("[the still running tests issue](https://x.example/1)", 'the "Still running" badge', "`still running`"):
            with self.subTest(fragment=fragment):
                self.assertEqual(lint(f"Nothing needed from you.\n\n- Tests, {fragment}: checked\n"), [])

    def test_news_in_code_or_details_is_not_checked(self):
        text = "Nothing needed from you.\n\n- Shipped: checked\n\n<details>\n<pre>still running</pre>\n</details>\n"
        self.assertEqual(lint(text), [])


class InProgress(unittest.TestCase):
    def test_work_in_progress_as_not_checked_fails(self):
        for line in ("- Tests running: not checked", "- Publish: in progress, not checked"):
            with self.subTest(line=line):
                problems = lint(f"Nothing needed from you.\n\n{line}\n")
                self.assertTrue(any(p.startswith("in-progress-not-checked") for p in problems), problems)

    def test_paused_or_skipped_checks_pass(self):
        self.assertEqual(lint("Nothing needed from you.\n\n- Publish: paused for approval, not checked\n"), [])


class RepeatedLines(unittest.TestCase):
    PREVIOUS = "Nothing needed from you.\n\n- Build: checked\n- Old check: checked\n"

    def test_a_line_repeated_from_the_previous_reply_fails(self):
        text = "Nothing needed from you.\n\n- Build: checked\n- Publish, 2.4.0 served: checked\n"
        problems = lint(text, previous=self.PREVIOUS)
        self.assertTrue(any(p.startswith("repeat-line") for p in problems), problems)

    def test_the_shape_openers_and_structure_repeat_by_design(self):
        previous = "Nothing needed from you.\n\n- Old: checked\n\n<details>\n</details>\n"
        self.assertEqual(lint("Nothing needed from you.\n\n- New: checked\n", previous=previous), [])
        self.assertEqual(lint("What you need to do\n1. Approve [a](https://x.example/1).\n\n- New: checked\n",
                              previous="What you need to do\n1. Approve [b](https://x.example/2).\n\n- Old: checked\n"), [])

    def test_a_link_only_line_repeats_by_design(self):
        line = "[Details](https://example.com/reports/release-2.4.0)"
        self.assertEqual(lint(f"Nothing needed from you.\n\n- New: checked\n{line}\n", previous=f"Nothing needed from you.\n\n- Old: checked\n{line}\n"), [])

    def test_the_message_names_the_line_number_and_never_echoes_it(self):
        previous = "Nothing needed from you.\n\n- Build: checked\n"
        problems = lint("Nothing needed from you.\n\n- Other: checked\n- Build: checked\n", previous=previous)
        self.assertEqual(problems, ["repeat-line: line 4 above Details equals a line of the previous reply "
                                    "(openers, blank and link-only lines aside); keep only what is new"])

    def test_no_previous_reply_means_no_repeat_check(self):
        self.assertEqual(lint("Nothing needed from you.\n\n- Build: checked\n"), [])

    def test_details_and_code_lines_are_not_compared(self):
        previous = "Nothing needed from you.\n\n- New: checked\n\n<details>\nlog line here\n</details>\n"
        text = "Nothing needed from you.\n\n- Other: checked\n\n<details>\nlog line here\n</details>\n"
        self.assertEqual(lint(text, previous=previous), [])


class StatusAnswers(unittest.TestCase):
    def test_over_sixty_words_fails_only_for_a_status_question(self):
        self.assertTrue(any(p.startswith("status-60") for p in lint(LONG, status=True)))
        self.assertEqual(lint(LONG), [])

    def test_at_most_sixty_words_passes(self):
        text = "Nothing needed from you.\n\n- " + " ".join(["word"] * 50) + ": checked\n"
        self.assertEqual(lint(text, status=True), [])

    def test_details_do_not_count(self):
        text = "Nothing needed from you.\n\n- Shipped: checked\n\n<details>\n" + " ".join(["word"] * 300) + "\n</details>\n"
        self.assertEqual(lint(text, status=True), [])

    def test_the_answer_comes_first_as_a_sentence(self):
        for opening in ("- Shipped: checked", "## Status", "<details>"):
            with self.subTest(opening=opening):
                text = f"{opening}\n\nNothing needed from you.\n"
                self.assertTrue(any(p.startswith("status-60: the answer") for p in lint(text, status=True)))

    def test_the_shape_heading_may_open_a_status_answer(self):
        text = "## What you need to do\n1. Approve [the request](https://x.example/1).\n\n- Done: checked\n"
        self.assertEqual(lint(text, status=True), [])


class Flags(unittest.TestCase):
    def cli(self, *args, text):
        script = str(SCRIPT)
        return subprocess.run([sys.executable, script, *args], input=text, text=True, capture_output=True, check=False)

    def test_previous_file_and_status_flags_reach_the_rules(self):
        with tempfile.TemporaryDirectory() as tmp:
            previous = Path(tmp) / "last.md"
            previous.write_text("Nothing needed from you.\n\n- Build: checked\n")
            repeated = "Nothing needed from you.\n\n- Build: checked\n- Publish, 2.4.0 served: checked\n"
            proc = self.cli("--previous", str(previous), text=repeated)
            self.assertEqual(proc.returncode, 1)
            self.assertIn("repeat-line", proc.stdout)
            self.assertEqual(self.cli("--previous", str(previous), text=GOOD_NOTHING_NEEDED).returncode, 0)
            proc = self.cli("--status", text=LONG)
            self.assertEqual(proc.returncode, 1)
            self.assertIn("status-60", proc.stdout)

    def test_previous_must_be_a_small_regular_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            big = Path(tmp) / "big.md"
            big.write_text("x" * (64 * 1024 + 1))
            proc = self.cli("--previous", str(big), text=GOOD_NOTHING_NEEDED)
            self.assertEqual(proc.returncode, 1)
            self.assertNotIn("big.md", proc.stderr)
        if Path("/dev/zero").exists():
            proc = subprocess.run([sys.executable, str(SCRIPT), "--previous", "/dev/zero"], input=GOOD_NOTHING_NEEDED,
                                  text=True, capture_output=True, check=False, timeout=20)
            self.assertEqual(proc.returncode, 1)

    def test_errors_never_echo_what_was_typed(self):
        proc = self.cli("--surface", "emailzz", text=GOOD_NOTHING_NEEDED)
        self.assertEqual(proc.returncode, 1)
        self.assertNotIn("emailzz", proc.stderr + proc.stdout)
        proc = self.cli("--previous", "missing-reply-file.md", text=GOOD_NOTHING_NEEDED)
        self.assertEqual(proc.returncode, 1)
        self.assertNotIn("missing-reply-file", proc.stderr + proc.stdout)
        proc = self.cli("--bogus-flag", text=GOOD_NOTHING_NEEDED)
        self.assertNotIn("bogus-flag", proc.stderr + proc.stdout)



class OwnerStepBesideNothingNeeded(unittest.TestCase):
    def test_owner_step_beside_nothing_needed_fails(self):
        for line in ("- You must approve the merge: not checked", "- Owner creates the release tag: not checked",
                     "- You decide on the rollout: not checked", "- The owner needs to merge the fix: not checked",
                     "- Decide on the rollout, you: not checked", "- Merge PR 5, you: not checked", "- Owner: merge PR 5",
                     "- Your call: approve or reject the release", "- You need to merge PR 5; CI is not green yet",
                     "- You must approve the deploy, or it will not ship", "- You must create a token without admin scope"):
            with self.subTest(line=line):
                problems = lint(f"Nothing needed from you.\n\n{line}\n")
                self.assertTrue(any(p.startswith("nothing-needed:") for p in problems), problems)

    def test_completed_work_and_negated_owner_lines_pass(self):
        for line in ("- Disabled auto-merge for your patch: checked",
                     "- You no longer need to approve the release: checked",
                     "- Approval by you was not needed: checked",
                     "- Merged for you, see [the approve step](https://example.com/approve): checked",
                     "- The `merge` for your patch is done: checked"):
            with self.subTest(line=line):
                self.assertEqual(lint(f"Nothing needed from you.\n\n{line}\n"), [])

    def test_fix_round_one_examples_pass_and_the_pending_step_fails(self):
        for line in ("- Disabled auto-merge for your patch: checked", "- Ran `gh pr merge` for your fix: checked",
                     "- You no longer need to approve the release: checked",
                     "- The merge queue for your repo is empty: checked"):
            with self.subTest(line=line):
                self.assertEqual(lint(f"Nothing needed from you.\n\n{line}\n"), [])
        self.assertTrue(any(p.startswith("nothing-needed:") for p in
                            lint("Nothing needed from you.\n\n- You must approve the merge of the patch: not checked\n")))

    def test_markup_is_stripped_from_the_owner_step_check(self):
        for line in ("- Ran `gh pr merge` for your fix: checked", "- Merged for you, see [approve it](https://example.com): checked"):
            with self.subTest(line=line):
                self.assertFalse(reply_lint.owner_step(line))

    def test_owner_word_or_action_alone_passes(self):
        self.assertEqual(lint("Nothing needed from you.\n\n- The owner list is empty: checked\n"), [])
        self.assertEqual(lint("Nothing needed from you.\n\n- The patch was merged: checked\n"), [])

    def test_needs_you_list_that_is_not_empty_fails(self):
        self.assertTrue(any(p.startswith("nothing-needed:") for p in lint(SHAPE, needs_you=True)))
        self.assertEqual(lint(SHAPE, needs_you=False), [])
        self.assertEqual(lint(SHAPE), [])


class OwnerStepLoopholes(unittest.TestCase):
    def test_please_and_bare_imperatives_are_owner_steps(self):
        for line in ("- Please merge PR 5: not checked", "Please merge PR 5", "- Decide whether to ship: not checked",
                     "- Approve the rollout, then tell us: not checked", "1. Create the release tag: not checked",
                     "- CI is green, please approve the deploy: not checked", "- When CI passes, merge PR 5: not checked"):
            with self.subTest(line=line):
                problems = lint(f"Nothing needed from you.\n\n{line}\n")
                self.assertTrue(any(p.startswith("nothing-needed:") for p in problems), problems)
        for line in ("- Merge of the patch done: checked", "- Merged the patch: checked", "- Decided the rollout: checked",
                     "- Merge done: checked", "- Merge commit is signed: checked", "- Merges to main are frozen: checked",
                     "- Patch 5: merge blocked by CI: checked", "- Decide: checked"):
            with self.subTest(line=line):
                self.assertEqual(lint(f"Nothing needed from you.\n\n{line}\n"), [])

    def test_hyphenated_re_actions_are_owner_steps_and_negated_ones_pass(self):
        for line in ("- You must re-approve the deploy: not checked", "- Owner re-merges PR 5: not checked",
                     "- You need to re-create the token: not checked", "- You re-decide the rollout: not checked"):
            with self.subTest(line=line):
                problems = lint(f"Nothing needed from you.\n\n{line}\n")
                self.assertTrue(any(p.startswith("nothing-needed:") for p in problems), problems)
        for line in ("- You no longer need to re-approve the deploy: checked",
                     "- You must not re-approve the deploy: checked", "- Auto-merge is on for your patch: checked",
                     "- You do not need to approve the merge: checked",
                     "- You do not need to merge or approve anything: checked",
                     "- You do not need to approve; the bot merges it: checked",
                     "- You do not need to approve, CI merges it: checked",
                     "- You no longer need to approve or merge the release: checked",
                     "- You don't have to merge or approve anything: checked"):
            with self.subTest(line=line):
                self.assertEqual(lint(f"Nothing needed from you.\n\n{line}\n"), [])

    def test_owner_word_across_commas_and_clauses_fails(self):
        for line in ("- You, as owner, must merge it: not checked", "- You, the owner, must approve the deploy",
                     "- Your PR, once green, needs a merge", "- You should, once CI passes, approve",
                     "- Your team, not the bot, must approve", "- You need to (after CI) merge it",
                     "- Your approval is needed. Merge after"):
            with self.subTest(line=line):
                problems = lint(f"Nothing needed from you.\n\n{line}\n")
                self.assertTrue(any(p.startswith("nothing-needed:") for p in problems), problems)

    def test_pending_step_after_a_negated_clause_fails(self):
        for line in ("- Not ready to merge, you must approve the deploy: not checked",
                     "- Nothing to merge, you must approve the deploy: not checked",
                     "- You must not merge before you approve the deploy: not checked",
                     "- Don't merge until you approve the deploy: not checked"):
            with self.subTest(line=line):
                problems = lint(f"Nothing needed from you.\n\n{line}\n")
                self.assertTrue(any(p.startswith("nothing-needed:") for p in problems), problems)

    def test_nothing_for_you_to_act_on_passes(self):
        for line in ("- Nothing for you to approve: checked", "- Nothing for you to merge: checked",
                     "- Nothing you must re-approve: checked"):
            with self.subTest(line=line):
                self.assertEqual(lint(f"Nothing needed from you.\n\n{line}\n"), [])

    def test_owner_word_covers_owners_and_yourself(self):
        self.assertTrue(reply_lint.OWNER_WORD.search("Owners must approve it"))
        self.assertTrue(reply_lint.OWNER_WORD.search("Yourself: approve it"))
        for line in ("- Owners must approve the deploy: not checked", "- Yourself to approve the rollout: not checked",
                     "- Yours to merge: not checked"):
            with self.subTest(line=line):
                self.assertTrue(reply_lint.owner_step(line))
                problems = lint(f"Nothing needed from you.\n\n{line}\n")
                self.assertTrue(any(p.startswith("nothing-needed:") for p in problems), problems)


class CheckClaimsNeedALink(unittest.TestCase):
    def test_checks_claim_without_a_link_fails(self):
        for claim in ("- Checks pass on the release commit: checked", "- Merged at validated head: checked"):
            with self.subTest(claim=claim):
                problems = lint(f"Nothing needed from you.\n\n{claim}\n")
                self.assertTrue(any(p.startswith("checks-link:") for p in problems), problems)

    def test_checks_claim_with_a_link_or_not_checked_passes(self):
        for line in ("- Checks pass on the [release commit](https://ci.example.com/runs/881): checked",
                     "- Checks pass, https://ci.example.com/runs/881: checked",
                     "- Merged at validated head: Not checked.",
                     "- Checks passed on [CI](https://ci.example.com/runs/881): checked"):
            with self.subTest(line=line):
                self.assertEqual(lint(f"Nothing needed from you.\n\n{line}\n"), [])

    def test_checks_words_in_code_or_quotes_are_not_claims(self):
        self.assertEqual(lint("Nothing needed from you.\n\n- Ran `checks pass` in the lint: checked\n"), [])
        self.assertEqual(lint('Nothing needed from you.\n\n- The "checks pass" label is gone: checked\n'), [])

    def test_a_checks_claim_in_details_is_not_checked(self):
        text = "Nothing needed from you.\n\n- Shipped: checked\n\n<details>\nChecks pass\n</details>\n"
        self.assertEqual(lint(text), [])


class YouSaidNeedsALink(unittest.TestCase):
    def test_you_said_asked_or_decided_without_a_link_fails(self):
        for line in ("- You said to keep the rules short: checked", "- You asked for a split: checked",
                     "- You decided the order: checked"):
            with self.subTest(line=line):
                problems = lint(f"Nothing needed from you.\n\n{line}\n")
                self.assertTrue(any(p.startswith("quote-link:") for p in problems), problems)

    def test_you_said_with_a_link_passes(self):
        for line in ("- You asked for [shorter rules](https://example.com/comments/154): checked",
                     "- You decided the order, https://example.com/comments/154: checked"):
            with self.subTest(line=line):
                self.assertEqual(lint(f"Nothing needed from you.\n\n{line}\n"), [])


class NeedsYouFlag(unittest.TestCase):
    def cli(self, *args, text):
        return subprocess.run([sys.executable, str(SCRIPT), *args], input=text, text=True, capture_output=True, check=False)

    def test_non_empty_needs_you_file_fails_nothing_needed(self):
        with tempfile.TemporaryDirectory() as tmp:
            listed = Path(tmp) / "needs-you.txt"
            listed.write_text("Approve the release signing request\n")
            proc = self.cli("--needs-you", str(listed), text=SHAPE)
            self.assertEqual(proc.returncode, 1)
            self.assertIn("nothing-needed", proc.stdout)
            listed.write_text("  \n")
            self.assertEqual(self.cli("--needs-you", str(listed), text=SHAPE).returncode, 0)

    def test_unreadable_needs_you_file_is_an_error_that_does_not_echo_its_name(self):
        proc = self.cli("--needs-you", "missing-needs-list.txt", text=SHAPE)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("--needs-you file cannot be read", proc.stderr)
        self.assertNotIn("missing-needs-list", proc.stderr + proc.stdout)

JANITOR_SCRIPT = ROOT / "plugins/task-janitor/skills/task-janitor/scripts/janitor.mjs"
JANITOR_SNAPSHOT = ROOT / "plugins/task-janitor/fixtures/janitor/snapshot.json"
DETAILS = "<details>\n<summary>Report</summary>\n\n- #12 is in the list\nShould I keep it?\n\n</details>\n"


def janitor_stack_reply():
    """The janitor snapshot report in stack shape: checked lines above, the report inside Details."""
    report = subprocess.run([shutil.which("node") or "node", str(JANITOR_SCRIPT), "report", str(JANITOR_SNAPSHOT),
                             "--today", "2026-11-26"], capture_output=True, text=True, check=True).stdout
    return ("Nothing needed from you.\n\n- Read 15 open issues: checked\n- 16 findings, none applied: checked\n\n"
            "<details>\n<summary>Janitor report, 2026-11-26</summary>\n\n" + report + "\n</details>\n")


class DetailsScope(unittest.TestCase):
    """Naming, questions and the lone-question check read only the text above a Details block."""

    def test_janitor_report_in_details_passes(self):
        self.assertTrue(shutil.which("node"), "node 20 or later is needed to render the janitor report")
        text = janitor_stack_reply()
        self.assertIn("#11", text)
        self.assertEqual(lint(text), [])
        self.assertEqual(lint(text, surface="github"), [])

    def test_bare_hash_number_above_details_fails(self):
        text = "Nothing needed from you.\n\n- Read #12: checked\n\n" + DETAILS
        self.assertIn("plain-name: name it in words: #12", lint(text))

    def test_question_above_details_fails(self):
        text = "Nothing needed from you.\n\n- Shipped: checked\n\nShould I delete the old backups?\n\n" + DETAILS
        self.assertTrue(any(p.startswith("question-in-body") for p in lint(text)), lint(text))

    def test_hash_number_and_question_inside_details_pass(self):
        text = "Nothing needed from you.\n\n- Shipped: checked\n\n" + DETAILS
        self.assertEqual(lint(text), [])
        self.assertEqual(lint(text, surface="github"), [])

    def test_lone_question_ignores_details_text(self):
        text = "Merge the release?\n- Yes: it ships.\n- No: it waits.\n\n" + DETAILS
        self.assertEqual(lint(text, surface="github"), [])
        self.assertEqual(lint(text, surface="ask"), [])


class DetailsLoopholes(unittest.TestCase):
    """Each case from issue 171 fails on main's lint and passes with the fix."""
    BASE = "Nothing needed from you.\n\n- Shipped: checked\n\n"

    def test_an_empty_details_line_does_not_hide_the_text_after_it(self):
        for tail in ("<details></details>\n- Read #12: checked\n", "<details>\n</details>\nRead #12 after it: checked\n"):
            with self.subTest(tail=tail):
                self.assertIn("plain-name: name it in words: #12", lint(self.BASE + tail))
        self.assertTrue(any(p.startswith("question-in-body") for p in lint(self.BASE + "<details></details>\nShould I delete the backups?\n")))

    def test_a_details_line_in_a_code_fence_is_not_a_block(self):
        self.assertIn("plain-name: name it in words: #12", lint(self.BASE + "```\n<details>\n```\n\nRead #12 in the log: checked\n"))
        self.assertTrue(any(p.startswith("question-in-body") for p in lint(self.BASE + "~~~\n<details>\n~~~\nShould I keep it?\n")))

    def test_a_tag_that_is_not_details_is_text(self):
        self.assertIn("plain-name: name it in words: #12", lint(self.BASE + "<detailsx>\nRead #12 here: checked\n"))
        self.assertTrue(any(p.startswith("question-in-body") for p in lint(self.BASE + "<detailsx>\nShould I keep it?\n")))

    def test_text_after_the_closing_tag_is_read(self):
        problems = lint(self.BASE + "<details>\nhidden #12\n</details>\nRead #12 after it: checked\n")
        self.assertEqual(sum(p.startswith("plain-name") for p in problems), 1, problems)
        self.assertTrue(any(p.startswith("question-in-body") for p in lint(self.BASE + "<details>\nlog\n</details>\nShould I keep it?\n")))

    def test_text_between_details_blocks_is_read(self):
        text = self.BASE + "<details>\nlog\n</details>\n\nRead #12 between: checked\n\n<details>\nmore\n</details>\n"
        self.assertIn("plain-name: name it in words: #12", lint(text))

    def test_the_summary_is_read_even_when_it_spans_lines(self):
        self.assertIn("plain-name: name it in words: #12", lint(self.BASE + "<details>\n<summary>See #12</summary>\n\nbody\n</details>\n"))
        self.assertIn("plain-name: name it in words: #12", lint(self.BASE + "<details>\n<summary>\nRead #12 first\n</summary>\n\nbody\n</details>\n"))
        self.assertTrue(any(p.startswith("question-in-body") for p in
                            lint(self.BASE + "<details>\n<summary>Should I merge it?</summary>\n\nbody\n</details>\n")))

    def test_a_lone_question_reads_the_text_after_details(self):
        text = "Merge the release?\n- Yes: it ships.\n- No: it waits.\n\n<details>\nlog\n</details>\nRead #12 after it: checked\n"
        self.assertIn("plain-name: name it in words: #12", lint(text, surface="github"))

    def test_details_content_and_block_openers_stay_unchecked(self):
        self.assertEqual(lint(self.BASE + "<details>\n<summary>Log</summary>\n\nRead #12 in the log\nShould I keep it?\n</details>\n"), [])
        self.assertEqual(lint(self.BASE + "<details open>\n#12 inside\n</details>\n"), [])
        self.assertEqual(lint(self.BASE + "<details >\nShould I keep it?\n</details>\n"), [])


class DetailsReview(unittest.TestCase):
    """Review fixes: a reused summary label is not a repeat, a question in a summary is asked, blocks nest."""
    BASE = "Nothing needed from you.\n\n- Shipped: checked\n\n"

    def test_a_reused_summary_label_is_not_a_repeated_line(self):
        previous = self.BASE + "<details>\n<summary>Commands</summary>\n\nls\n</details>\n"
        text = "Nothing needed from you.\n\n- Other: checked\n\n<details>\n<summary>Commands</summary>\n\npwd\n</details>\n"
        self.assertEqual(lint(text, previous=previous), [])

    def test_a_question_in_a_summary_fails_on_the_lone_question_path(self):
        text = "Merge the release?\n- Yes: it ships.\n- No: it waits.\n\n<details><summary>Should I also delete the backups?</summary>\nlog\n</details>\n"
        self.assertTrue(any(p.startswith("question-in-body") for p in lint(text, surface="github")), lint(text, surface="github"))

    def test_a_nested_block_keeps_its_content_unchecked(self):
        self.assertEqual(lint(self.BASE + "<details>\n<details>\ninner\n</details>\nouter #12\n</details>\n"), [])

    def test_a_summary_inside_a_nested_block_stays_hidden(self):
        text = self.BASE + "<details>\n<summary>Build logs</summary>\n<details>\n<summary>Retry #12: should I keep it?</summary>\nlog\n</details>\n</details>\n"
        self.assertEqual(lint(text), [])
        self.assertEqual(lint(text, surface="github"), [])
        top = self.BASE + "<details>\n<summary>See #12</summary>\nlog\n</details>\n"
        self.assertIn("plain-name: name it in words: #12", lint(top))

    def test_a_block_reopened_on_the_same_line_keeps_its_content_unchecked(self):
        self.assertEqual(lint(self.BASE + "<details></details><details>\n#12\n</details>\n"), [])


class RuleNames(unittest.TestCase):
    """Each message of the four named rules starts with its rule name."""

    def test_each_message_starts_with_its_rule_name(self):
        cases = (
            ("action-first:", "What you need to do\n\n- Done: checked\n", {}),
            ("action-first:", "TLDR: the build passed.\n", {}),
            ("action-link:", "What you need to do\n1. Approve the request in the dashboard.\n\n- Done: checked\n", {}),
            ("plain-name:", "Nothing needed from you.\n\n- See #12: checked\n", {}),
            ("length:", "Nothing needed from you.\n\n- Shipped: checked\n", {"limit": 3}),
            ("length:", ASK, {"limit": 5, "surface": "ask"}),
        )
        for rule, text, options in cases:
            with self.subTest(rule=rule):
                problems = lint(text, **options)
                self.assertTrue(problems, rule)
                self.assertTrue(all(p.startswith(rule + " ") for p in problems), problems)


if __name__ == "__main__":
    unittest.main()
