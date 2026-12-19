"""Offline checks for the dispatcher-board launch script. A stub gh answers from routes; nothing touches GitHub."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

PLUGIN = Path(__file__).resolve().parents[1] / "plugins" / "dispatcher-board"
SKILL = PLUGIN / "skills" / "dispatcher-board"
LAUNCH = SKILL / "scripts" / "launch.py"
REPO = "example/app"
BRANCH = "claude/task-26-launch"
SHA = "1234567890abcdef1234567890abcdef12345678"
OTHER_SHA = "0" * 40
CONSULT = "https://github.com/example/app/issues/26#issuecomment-900"
RULES_START = "Launch rules, added to every child prompt"
RULES_END = "then end with BLOCKED <what>, <what would unblock>\n"

STUB = f"""#!{sys.executable}
import json, os, sys
args = sys.argv[1:]
with open(os.environ["STUB_LOG"], "a") as log:
    log.write(json.dumps(args) + "\\n")
paths = [a for a in args if not a.startswith("-") and a != "api"]
routes = json.load(open(os.environ["STUB_ROUTES"]))
if not paths or paths[0] not in routes:
    sys.stderr.write("404\\n")
    sys.exit(1)
print(json.dumps(routes[paths[0]]))
"""

STACK = {
    "roles": {
        "poll": {"tier": "small", "effort": "low"},
        "child": {"tier": "small", "effort": "high", "fallback": "medium"},
        "validator": {"tier": "high", "effort": "high"},
        "planner": {"tier": "high", "effort": "high"},
    },
    "tiers": {
        "small": {"claude": "haiku", "codex": "Luna"},
        "medium": {"claude": "sonnet", "codex": "Terra"},
        "high": {"claude": "opus", "codex": "Sol"},
    },
}
CHILD_PROMPT = "Issue #{issue}: {title}. Goal: {goal}. Branch {branch}. Never bump a dependency. {never_list}"
BOARD = "Board\n\n<!-- board-state " + json.dumps({"running": [{"issue": 26, "branch": BRANCH}]}) + " -->\n"


def route_table():
    pull = {"number": 9, "state": "open", "head": {"sha": SHA}}
    return {
        f"repos/{REPO}/issues/7": {"body": BOARD},
        f"repos/{REPO}/issues/26": {"title": "Launch script", "body": "Part of #117.\n\n## Goal\nStart children.\n\n## Done when\nTests.", "labels": []},
        f"repos/{REPO}/issues/27": {"title": "Owned item", "body": "", "labels": [{"name": "owner"}]},
        f"repos/{REPO}/issues/28": {"title": "Not running", "body": "", "labels": []},
        f"repos/{REPO}/pulls?state=open&head=example:{BRANCH}&per_page=100": [pull],
        f"repos/{REPO}/pulls?state=open&head=example:claude/task-28-x&per_page=100": [],
    }


class LaunchCase(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)
        (self.dir / "gh").write_text(STUB)
        (self.dir / "gh").chmod(0o755)
        self.routes = route_table()
        self.config = {"repo": REPO, "board": 7, "ownerLogin": "alice", "childPrompt": CHILD_PROMPT,
                       "extraNever": [], "acceptedRed": [], "validator": {"extraChecks": ["Run the checks."]}}
        self.stack = json.loads(json.dumps(STACK))

    def write(self):
        (self.dir / "routes.json").write_text(json.dumps(self.routes))
        (self.dir / "config.json").write_text(json.dumps(self.config))
        (self.dir / "stack.json").write_text(json.dumps(self.stack))

    def launch(self, *args):
        self.write()
        env = {
            "PATH": os.environ["PATH"],
            "GH": str(self.dir / "gh"),
            "STUB_ROUTES": str(self.dir / "routes.json"),
            "STUB_LOG": str(self.dir / "calls.log"),
            "DISPATCHER_CONFIG": str(self.dir / "config.json"),
            "STACK_CONFIG": str(self.dir / "stack.json"),
        }
        proc = subprocess.run([sys.executable, "-I", str(LAUNCH), *args], cwd=self.dir, env=env,
                              capture_output=True, text=True, timeout=60)
        return proc.stdout + proc.stderr, proc.returncode

    def calls(self):
        log = self.dir / "calls.log"
        return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []

    def assertRefused(self, output, code):
        self.assertEqual(output.strip().splitlines()[-1] if output.strip() else "", f"ERR:{code}")


class RoleTable(LaunchCase):
    def test_child_starts_on_the_small_tier(self):
        out, rc = self.launch("child", "26")
        self.assertEqual(rc, 0, out)
        for line in ("tier: small", "model: haiku", "effort: high", "escalation: none",
                     "row: child small haiku effort high escalation none"):
            self.assertIn(line, out)

    def test_validator_starts_on_the_high_tier_at_the_current_head(self):
        out, rc = self.launch("validator", "26")
        self.assertEqual(rc, 0, out)
        self.assertIn("model: opus", out)
        self.assertIn("effort: high", out)
        self.assertIn(f"pull request: 9 at {SHA}", out)
        self.assertIn("Run the checks.", out)

    def test_planner_starts_on_the_high_tier(self):
        out, rc = self.launch("planner", "26")
        self.assertEqual(rc, 0, out)
        self.assertIn("model: opus", out)
        self.assertIn("read-only planner for issue #26", out)

    def test_models_config_overrides_the_tier(self):
        self.config["models"] = {"child": "high"}
        out, rc = self.launch("child", "26")
        self.assertEqual(rc, 0, out)
        self.assertIn("tier: high", out)
        self.assertIn("model: opus", out)

    def test_codex_names_come_from_the_tier_table(self):
        out, _ = self.launch("child", "26", "--runtime", "codex")
        self.assertIn("model: Luna", out)
        self.assertIn("runtime: codex", out)
        out, _ = self.launch("validator", "26", "--runtime", "codex")
        self.assertIn("model: Sol", out)

    def test_an_unknown_runtime_is_refused(self):
        out, rc = self.launch("child", "26", "--runtime", "gemini")
        self.assertEqual(rc, 1)
        self.assertRefused(out, "runtime")

    def test_a_tier_missing_from_the_table_is_refused(self):
        self.config["models"] = {"child": "custom-name"}
        out, _ = self.launch("child", "26")
        self.assertRefused(out, "tier")


class Escalation(LaunchCase):
    def test_child_on_the_fallback_tier_after_a_failed_step_runs_on_medium(self):
        out, rc = self.launch("child", "26", "--after", "2")
        self.assertEqual(rc, 0, out)
        self.assertIn("tier: medium", out)
        self.assertIn("model: sonnet", out)
        self.assertIn("escalation: after 2", out)
        self.assertIn("escalation after 2", out)

    def test_child_on_the_fallback_tier_with_a_consult_verdict_runs_on_medium(self):
        out, rc = self.launch("child", "26", "--consult", CONSULT)
        self.assertEqual(rc, 0, out)
        self.assertIn("model: sonnet", out)
        self.assertIn(f"escalation: consult {CONSULT}", out)

    def test_child_on_the_fallback_tier_without_a_record_is_refused(self):
        self.config["models"] = {"child": "medium"}
        out, rc = self.launch("child", "26")
        self.assertEqual(rc, 1)
        self.assertRefused(out, "escalation")

    def test_a_failed_step_counts_from_the_second_try(self):
        for bad in ("1", "0", "two", "-2"):
            with self.subTest(after=bad):
                out, rc = self.launch("child", "26", "--after", bad)
                self.assertEqual(rc, 1)
                self.assertRefused(out, "after")

    def test_a_consult_must_be_a_comment_url(self):
        out, rc = self.launch("child", "26", "--consult", "https://example.com/x")
        self.assertEqual(rc, 1)
        self.assertRefused(out, "consult")

    def test_after_and_consult_together_are_refused(self):
        out, rc = self.launch("child", "26", "--after", "2", "--consult", CONSULT)
        self.assertRefused(out, "usage")

    def test_only_a_child_escalates(self):
        out, rc = self.launch("validator", "26", "--after", "2")
        self.assertRefused(out, "escalation")

    def test_a_record_without_a_fallback_tier_is_refused(self):
        del self.stack["roles"]["child"]["fallback"]
        out, _ = self.launch("child", "26", "--after", "2")
        self.assertRefused(out, "no fallback tier")


class Validator(LaunchCase):
    def test_a_stale_sha_is_refused_and_not_echoed(self):
        out, rc = self.launch("validator", "26", "--sha", OTHER_SHA)
        self.assertEqual(rc, 1)
        self.assertRefused(out, "stale sha")
        self.assertNotIn(OTHER_SHA, out)

    def test_the_current_sha_is_accepted(self):
        out, rc = self.launch("validator", "26", "--sha", SHA)
        self.assertEqual(rc, 0, out)

    def test_a_sha_must_be_forty_hex_digits(self):
        out, _ = self.launch("validator", "26", "--sha", "xyz")
        self.assertRefused(out, "sha")

    def test_a_sha_is_only_for_the_validator(self):
        out, _ = self.launch("child", "26", "--sha", SHA)
        self.assertRefused(out, "sha")

    def test_a_validator_needs_a_running_row(self):
        out, _ = self.launch("validator", "28")
        self.assertRefused(out, "not running")

    def test_a_validator_needs_an_open_pull_request(self):
        self.routes[f"repos/{REPO}/issues/7"]["body"] = (
            "<!-- board-state " + json.dumps({"running": [{"issue": 28, "branch": "claude/task-28-x"}]}) + " -->")
        out, _ = self.launch("validator", "28")
        self.assertRefused(out, "no open pull request")

    def test_an_accepted_red_keeps_its_conclusion(self):
        self.config["acceptedRed"] = ["lint", {"name": "code-scanning", "conclusion": "cancelled"}]
        out, rc = self.launch("validator", "26")
        self.assertEqual(rc, 0, out)
        self.assertIn("Accepted reds are only those in lint, code-scanning (cancelled).", out)

    def test_a_validator_reads_the_pull_request_of_the_running_branch(self):
        self.launch("validator", "26")
        self.assertIn(["api", "--paginate", f"repos/{REPO}/pulls?state=open&head=example:{BRANCH}&per_page=100"],
                      self.calls())


class Refusals(LaunchCase):
    def test_an_owner_labelled_item_is_never_started(self):
        out, rc = self.launch("child", "27")
        self.assertEqual(rc, 1)
        self.assertRefused(out, "owner label")

    def test_errors_never_echo_typed_arguments(self):
        sentinel = "SENTINEL9q"
        cases = [
            [sentinel, "26"], ["child", sentinel], ["child", "26", "--runtime", sentinel],
            ["child", "26", "--after", sentinel], ["child", "26", "--consult", sentinel],
            ["child", "26", "--branch", sentinel + " x"], ["child", "26", "--bogus", sentinel],
            ["child", "26", "--sha", sentinel], ["validator", "26", "--sha", sentinel],
            ["child", "26", "--after"],
        ]
        for args in cases:
            with self.subTest(args=args):
                out, rc = self.launch(*args)
                self.assertEqual(rc, 1)
                self.assertNotIn(sentinel, out)
                self.assertRegex(out.strip(), r"^ERR:[a-z -]+$")

    def test_an_unknown_role_is_refused(self):
        for role in ("poll", "consult", "design"):
            with self.subTest(role=role):
                out, _ = self.launch(role, "26")
                self.assertRefused(out, "role")

    def test_a_bad_issue_is_refused(self):
        for issue in ("0", "abc", "26x"):
            with self.subTest(issue=issue):
                out, _ = self.launch("child", issue)
                self.assertRefused(out, "issue")

    def test_missing_config_is_refused(self):
        out, rc = self.launch_without_config()
        self.assertRefused(out, "config file")

    def test_missing_role_table_is_refused(self):
        out, _ = self.launch_without_stack()
        self.assertRefused(out, "stack file")

    def test_a_gh_failure_is_refused(self):
        del self.routes[f"repos/{REPO}/issues/26"]
        out, _ = self.launch("child", "26")
        self.assertRefused(out, "gh issue")

    def test_a_placeholder_nothing_fills_is_refused(self):
        self.config["childPrompt"] = "Issue {issue}, then {no_such_value}."
        out, rc = self.launch("child", "26")
        self.assertEqual(rc, 1)
        self.assertEqual(out.strip(), "ERR:unfilled no_such_value")

    def launch_without_config(self):
        self.write()
        (self.dir / "config.json").unlink()
        return self._run()

    def launch_without_stack(self):
        self.write()
        (self.dir / "stack.json").unlink()
        return self._run()

    def _run(self):
        env = {"PATH": os.environ["PATH"], "GH": str(self.dir / "gh"), "STUB_ROUTES": str(self.dir / "routes.json"),
               "STUB_LOG": str(self.dir / "calls.log"), "DISPATCHER_CONFIG": str(self.dir / "config.json"),
               "STACK_CONFIG": str(self.dir / "stack.json")}
        proc = subprocess.run([sys.executable, "-I", str(LAUNCH), "child", "26"], cwd=self.dir, env=env,
                              capture_output=True, text=True, timeout=60)
        return proc.stdout + proc.stderr, proc.returncode


class NeverListRendered(LaunchCase):
    """The never-list lines moved here from the child template test: they must reach the child's prompt."""

    def test_child_prompt_never_list_keeps_its_lines(self):
        # No childPrompt: the bundled template is rendered, so this checks what a child without a host prompt receives.
        self.config.pop("childPrompt")
        out, rc = self.launch("child", "26")
        self.assertEqual(rc, 0, out)
        for phrase in ("Never connect to or query a database directly", "dismiss a code scanning alert", "a flag audience",
                       "print or write a secret", "commit a secret", "Never bump a dependency",
                       "raise any limit", "dated hold"):
            self.assertIn(phrase, out)

    def test_every_skill_bullet_becomes_a_never_sentence(self):
        text = (SKILL / "SKILL.md").read_text()
        section = re.search(r"^## 2\. .*?\n(.*?)^## 3\.", text, re.M | re.S).group(1)
        bullets = re.findall(r"^- .+$", section, re.M)
        self.config["childPrompt"] = "{never_list}"
        out, _ = self.launch("child", "26")
        self.assertEqual(out.split("--- prompt ---\n")[1].count("Never "), len(bullets))

    def test_extra_never_lines_follow_the_skill_list(self):
        self.config["extraNever"] = ["Push a commit to main directly."]
        self.config["childPrompt"] = "{never_list}"
        out, _ = self.launch("child", "26")
        self.assertIn("Push a commit to main directly.\n\n" + RULES_START, out)
        self.config["childPrompt"] = "{extra_never}"
        out, _ = self.launch("child", "26")
        self.assertIn("--- prompt ---\nPush a commit to main directly.\n\n" + RULES_START, out)
        self.assertTrue(out.endswith(RULES_END), out[-80:])


class PrCountsCommand(LaunchCase):
    """The child is told the command that prints its branch's size; the path is filled, never left as a placeholder."""

    def test_bundled_child_prompt_names_the_pr_counts_command(self):
        self.config.pop("childPrompt")
        out, rc = self.launch("child", "26")
        self.assertEqual(rc, 0, out)
        self.assertRegex(out, r"the counts `python3 -I [^`]*scripts/pr-counts\.py claude/task-26` prints")
        self.assertNotIn("{pr_counts}", out)


class ChildRules(LaunchCase):
    """Every child prompt, the host's or the bundled one, ends with the launch rules; no other role gets them."""

    def test_a_host_child_prompt_gets_the_launch_rules_last(self):
        out, rc = self.launch("child", "26")
        self.assertEqual(rc, 0, out)
        self.assertIn(RULES_START, out)
        self.assertTrue(out.endswith(RULES_END), out[-120:])
        for phrase in ("do not use a question tool", "sleep, poll or schedule wake-ups", "send_message or add_repo",
                       "Write only in your clone and scratch directory", "SPEC, FIX: and DECISION:",
                       'comment "## Blocked on you"', "BLOCKED <what>, <what would unblock>"):
            self.assertIn(phrase, out)

    def test_the_bundled_child_prompt_gets_the_launch_rules_last(self):
        self.config.pop("childPrompt")
        out, rc = self.launch("child", "26")
        self.assertEqual(rc, 0, out)
        self.assertIn("Build exactly what the issue's Goal", out)
        self.assertTrue(out.endswith(RULES_END), out[-120:])

    def test_the_bundled_child_prompt_names_the_same_last_line(self):
        self.config.pop("childPrompt")
        out, _ = self.launch("child", "26")
        self.assertIn("Last line, exactly: `PUSHED <sha> PR <n>` or `BLOCKED <what>, <what would unblock>`.", out)

    def test_validator_and_planner_prompts_get_no_launch_rules(self):
        for role in ("validator", "planner"):
            with self.subTest(role=role):
                out, rc = self.launch(role, "26")
                self.assertEqual(rc, 0, out)
                self.assertNotIn(RULES_START, out)


class Attach(LaunchCase):
    """Each other repository the issue links is printed once as ATTACH: owner/name, before the prompt."""

    def set_body(self, body):
        self.routes[f"repos/{REPO}/issues/26"]["body"] = body

    def test_linked_repositories_print_attach_lines_in_order(self):
        self.set_body("Part of #117.\n\nSee https://github.com/example/other/issues/3 and example/third#4.\n"
                      "Again https://github.com/example/other/pull/8, https://github.com/Example/APP/issues/2 "
                      "and https://github.com/example/tools.git.")
        out, rc = self.launch("child", "26")
        self.assertEqual(rc, 0, out)
        attach = [line for line in out.splitlines() if line.startswith("ATTACH: ")]
        self.assertEqual(attach, ["ATTACH: example/other", "ATTACH: example/third", "ATTACH: example/tools"])

    def test_attach_lines_come_before_the_prompt(self):
        self.set_body("See https://github.com/example/other/issues/3.")
        out, _ = self.launch("child", "26")
        self.assertLess(out.index("ATTACH: example/other"), out.index("--- prompt ---"))

    def test_the_issue_repository_is_never_attached(self):
        self.set_body("https://github.com/example/app/issues/9 and example/app#2")
        out, _ = self.launch("child", "26")
        self.assertNotIn("ATTACH:", out)

    def test_github_pages_that_are_not_repositories_are_never_attached(self):
        self.set_body("Project https://github.com/orgs/example/projects/1, profile https://github.com/settings/profile, "
                      "asset https://github.com/user-attachments/assets/abc, app https://github.com/apps/claude, "
                      "and https://github.com/example/other/issues/3.")
        out, rc = self.launch("child", "26")
        self.assertEqual(rc, 0, out)
        attach = [line for line in out.splitlines() if line.startswith("ATTACH: ")]
        self.assertEqual(attach, ["ATTACH: example/other"])

    def test_no_link_prints_no_attach_line(self):
        out, rc = self.launch("child", "26")
        self.assertEqual(rc, 0, out)
        self.assertNotIn("ATTACH:", out)

    def test_every_role_prints_its_attach_lines(self):
        self.set_body("See https://github.com/example/other/issues/3.")
        for role in ("validator", "planner"):
            with self.subTest(role=role):
                out, rc = self.launch(role, "26")
                self.assertEqual(rc, 0, out)
                self.assertIn("ATTACH: example/other", out)


class ReadOnly(LaunchCase):
    def test_script_has_no_write_methods(self):
        text = LAUNCH.read_text()
        self.assertIsNone(re.search(r"\b(?:POST|PATCH|PUT|DELETE)\b", text, re.IGNORECASE))
        self.assertIsNone(re.search(r"(?:^|\s)(?:-X|--method|-f|-F|--field|--raw-field|--input)\b", text, re.M))

    def test_every_call_is_a_read(self):
        self.launch("validator", "26")
        self.assertTrue(self.calls())
        for args in self.calls():
            self.assertEqual(args[0], "api")
            self.assertFalse(set(args[1:]) & {"-X", "--method", "-f", "-F", "--field", "--input"})

    def test_standard_library_only(self):
        imports = re.findall(r"^(?:import|from) ([a-z_]+)", LAUNCH.read_text(), re.M)
        self.assertTrue(set(imports) <= set(sys.stdlib_module_names), imports)


class Tracker(LaunchCase):
    """The item and the board come from tracker; a public tracker is refused; children get the tracker attached."""

    def move_to(self, name="example/board", private=True):
        for key in [k for k in list(self.routes) if k.startswith(f"repos/{REPO}/issues")]:
            self.routes[key.replace(f"repos/{REPO}/", f"repos/{name}/", 1)] = self.routes[key]
        self.routes[f"repos/{name}"] = {"full_name": name, "private": private}
        self.config["tracker"] = name
        self.config.pop("childPrompt", None)  # the bundled child prompt names the Part of line

    def test_the_item_and_the_board_come_from_the_tracker(self):
        self.move_to()
        out, rc = self.launch("child", "26")
        self.assertEqual(rc, 0, out)
        self.assertIn("ATTACH: example/board", out)
        paths = [c[-1] for c in self.calls()]
        self.assertIn("repos/example/board/issues/26", paths)
        self.assertNotIn("repos/example/app/issues/26", paths)

    def test_a_tracker_that_differs_drops_the_part_of_line(self):
        self.move_to()
        out, _ = self.launch("child", "26")
        prompt = out.split("--- prompt ---", 1)[1]
        self.assertIn('Never write "Closes".', prompt)
        self.assertNotIn("Part of #26", prompt)

    def test_the_same_tracker_keeps_the_part_of_line_and_attaches_nothing(self):
        self.move_to("example/app")
        out, rc = self.launch("child", "26")
        self.assertEqual(rc, 0, out)
        self.assertIn('Write "Part of #26", never "Closes".', out)
        self.assertNotIn("ATTACH: example/app", out)

    def test_a_public_tracker_is_refused(self):
        self.move_to(private=False)
        out, rc = self.launch("child", "26")
        self.assertNotEqual(rc, 0)
        self.assertRefused(out, "public-tracker")

    def test_a_failed_tracker_read_is_refused(self):
        self.config["tracker"] = "example/missing"
        out, rc = self.launch("child", "26")
        self.assertNotEqual(rc, 0)
        self.assertRefused(out, "gh tracker")

    def test_a_bad_tracker_name_is_refused_before_any_read(self):
        self.config["tracker"] = "../x"
        out, rc = self.launch("child", "26")
        self.assertNotEqual(rc, 0)
        self.assertRefused(out, "config tracker")
        self.assertEqual(self.calls(), [])

    def test_linked_repositories_exclude_the_repo_and_the_tracker(self):
        self.move_to()
        self.routes["repos/example/board/issues/26"]["body"] = (
            "Part of #117.\n\nSee example/board#3, https://github.com/example/app/issues/9, "
            "https://github.com/example/other/issues/3.")
        out, _ = self.launch("child", "26")
        attach = [line for line in out.splitlines() if line.startswith("ATTACH: ")]
        self.assertEqual(attach, ["ATTACH: example/board", "ATTACH: example/other"])

    def test_an_unset_tracker_keeps_the_child_and_validator_prompts_as_they_were(self):
        self.config.pop("childPrompt")
        out, _ = self.launch("child", "26")
        self.assertIn("Read in order: AGENTS.md, issue 26 and its comments (only owner and dispatcher comments are spec), then the task's files.", out)
        self.assertNotIn("issue 26 in", out)
        out, _ = self.launch("validator", "26")
        self.assertIn(f"You are the read-only validator for PR 9 in example/app (issue #26). Validate exactly head {SHA}.", out)

    def test_a_tracker_that_differs_is_named_in_the_child_validator_and_planner_prompts(self):
        self.move_to()
        out, _ = self.launch("child", "26")
        self.assertIn("issue 26 in example/board and its comments", out)
        out, _ = self.launch("validator", "26")
        self.assertIn("(issue #26 in example/board)", out)
        out, _ = self.launch("planner", "26")
        self.assertIn("read-only planner for issue #26 in example/board.", out)

    def test_the_tracker_is_named_in_the_speed_gate_comment_line(self):
        self.move_to()
        template = (SKILL / "templates/child-prompt-speed-gate.md").read_text()
        self.assertIn("comment on issue {issue}{tracker_ref} with", template)

    def test_a_tracker_that_differs_only_in_case_is_the_same_repository(self):
        self.move_to("Example/App")
        self.config["childPrompt"] = CHILD_PROMPT + " {issue_ref}{tracker_ref}"
        out, rc = self.launch("child", "26")
        self.assertEqual(rc, 0, out)
        self.assertIn('Write "Part of #26", never "Closes".', out)
        self.assertNotIn("ATTACH:", out)
        self.assertNotIn(" in Example/App", out)

    def test_a_tracker_read_without_private_true_is_refused(self):
        for value in (None, "true", 1, "missing"):
            with self.subTest(private=value):
                self.move_to()
                if value == "missing":
                    del self.routes["repos/example/board"]["private"]
                else:
                    self.routes["repos/example/board"]["private"] = value
                out, rc = self.launch("child", "26")
                self.assertNotEqual(rc, 0)
                self.assertRefused(out, "public-tracker")

    def test_a_tracker_reply_that_is_not_an_object_is_refused(self):
        self.move_to()
        self.routes["repos/example/board"] = [{"private": True}]
        out, rc = self.launch("child", "26")
        self.assertNotEqual(rc, 0)
        self.assertRefused(out, "gh tracker")

    def test_a_private_repository_with_no_tracker_reads_no_tracker(self):
        out, rc = self.launch("child", "26")
        self.assertEqual(rc, 0, out)
        self.assertNotIn("ATTACH: example/board", out)
        self.assertFalse([c for c in self.calls() if "example/board" in c[-1]])


NUMBER = r"(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten)"
SESSION_COUNT = re.compile(
    rf"\b{NUMBER}[\s-]+(?:child\s+)?(?:sessions?|children|child)\b"
    rf"|\b(?:up to|at most|max(?:imum)?|cap(?:ped)? at)\s+{NUMBER}\s+(?:\S+\s+){{0,2}}?(?:sessions?|children|child|parallel|slots?)\b"
    rf"|\bMAX_SESSIONS\W{{0,3}}{NUMBER}\b",
    re.IGNORECASE)
BOARD_SETUP = "plugins/dispatcher-board/skills/dispatcher-board/references/board-setup.md"
# A janitor golden output records observed session counts from a run, not a cap; rewording it would change that plugin's output.
OBSERVED_COUNTS = {"plugins/task-janitor/fixtures/session-janitor/summary.golden.md"}


class PlannerCap(LaunchCase):
    """The planner prompt prints the board's max, the one session cap; launch.py reads it from the board state."""

    def set_state(self, **keys):
        state = {"running": [{"issue": 26, "branch": BRANCH}], **keys}
        self.routes[f"repos/{REPO}/issues/7"] = {"body": "Board\n\n<!-- board-state " + json.dumps(state) + " -->\n"}

    def test_the_planner_prompt_prints_the_board_max(self):
        self.set_state(max=7)
        out, rc = self.launch("planner", "26")
        self.assertEqual(rc, 0, out)
        self.assertIn("within the 7-session cap.", out)
        self.assertNotIn("{max}", out)

    def test_an_absent_null_or_false_max_is_five(self):
        for keys in ({}, {"max": None}, {"max": False}):
            with self.subTest(keys=keys):
                self.set_state(**keys)
                out, rc = self.launch("planner", "26")
                self.assertEqual(rc, 0, out)
                self.assertIn("within the 5-session cap.", out)

    def test_the_max_is_clamped_as_poll_sh_clamps_it(self):
        for raw, shown in ((0, 1), (-4, 1), (3.9, 3), (10, 10), (99, 10)):
            with self.subTest(raw=raw):
                self.set_state(max=raw)
                out, rc = self.launch("planner", "26")
                self.assertEqual(rc, 0, out)
                self.assertIn(f"within the {shown}-session cap.", out)

    def test_a_max_that_is_not_a_number_is_refused(self):
        for raw in ("seven", True, [5]):
            with self.subTest(raw=raw):
                self.set_state(max=raw)
                out, rc = self.launch("planner", "26")
                self.assertEqual(rc, 1, out)
                self.assertRefused(out, "board max")

    def test_a_planner_needs_a_readable_board_state(self):
        self.routes[f"repos/{REPO}/issues/7"] = {"body": "no state here"}
        out, rc = self.launch("planner", "26")
        self.assertEqual(rc, 1, out)
        self.assertRefused(out, "board state")

    def test_the_child_prompt_reads_no_board_state(self):
        self.set_state(max="seven")
        out, rc = self.launch("child", "26")
        self.assertEqual(rc, 0, out)
        self.assertNotIn(f"repos/{REPO}/issues/7", [c[-1] for c in self.calls()])


class SessionCountWording(unittest.TestCase):
    """No markdown under plugins/ names a session count: the board's max is the one count, and board-setup.md sets it."""

    def test_no_markdown_names_a_session_count(self):
        found = []
        for path in sorted(PLUGIN.parent.rglob("*.md")):
            rel = path.relative_to(PLUGIN.parents[1]).as_posix()
            if rel in {BOARD_SETUP} | OBSERVED_COUNTS:
                continue
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                found += [f"{rel}:{number}: {match.group(0)!r}" for match in SESSION_COUNT.finditer(line)]
        self.assertEqual(found, [], "name the board's max instead of a count:\n" + "\n".join(found))

    def test_the_pattern_names_counts_and_not_other_numbers(self):
        for text in ("five sessions", "3 children", "up to 3 sessions", "up to 3 parallel child sessions",
                     "MAX_SESSIONS: 5", "Run 2 child sessions"):
            with self.subTest(text=text):
                self.assertIsNotNone(SESSION_COUNT.search(text))
        for text in ("at most three checked lines", "within the {max}-session cap.", "at least one production deploy"):
            with self.subTest(text=text):
                self.assertIsNone(SESSION_COUNT.search(text))


if __name__ == "__main__":
    unittest.main()
