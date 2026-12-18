"""Offline checks for the metrics plugin: metrics-config.py, finding-check.py, fixtures and skill wiring. No network, no secrets."""

from contextlib import redirect_stderr, redirect_stdout
import importlib.util
import io
import json
from pathlib import Path
import re
import tempfile
import unittest

PLUGIN = Path(__file__).resolve().parents[1] / "plugins" / "metrics"
FIXTURES = PLUGIN / "fixtures"


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), PLUGIN / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


config = load("metrics-config")
finding = load("finding-check")
GOOD = json.loads((FIXTURES / "config" / "good-2.json").read_text())


def run(module, argv, **kwargs):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = module.main(argv, **kwargs)
    return code, out.getvalue(), err.getvalue()


class Project(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / ".git").mkdir()
        (self.root / ".claude").mkdir()

    def put(self, name, text):
        (self.root / ".claude" / name).write_text(text)

    def write(self, data):
        path = self.root / "named.json"
        path.write_text(json.dumps(data))
        return str(path)


class Config(Project):
    def test_good_fixtures(self):
        code, out, _ = run(config, ["--config", str(FIXTURES / "config" / "good-2.json")])
        self.assertEqual(code, 0, out)
        self.assertIn("repo: acme/sample-app", out)

    def test_repo_falls_back_to_stack_json(self):
        self.put("metrics.json", (FIXTURES / "config" / "good-1.json").read_text())
        self.put("stack.json", json.dumps({"repo": "acme/sample-app"}))
        code, out, _ = run(config, [], cwd=self.root, env={})
        self.assertEqual(code, 0, out)
        self.assertIn("repo: acme/sample-app", out)

    def test_own_repo_wins_over_stack_json(self):
        self.put("metrics.json", (FIXTURES / "config" / "good-2.json").read_text())
        self.put("stack.json", json.dumps({"repo": "other/name"}))
        self.assertEqual(config.load(self.root, {})["repo"], "acme/sample-app")

    def test_missing_value_exits_1_and_names_it(self):
        code, out, _ = run(config, ["--config", str(FIXTURES / "config" / "good-1.json")], cwd=self.root)
        self.assertEqual(code, 1)
        self.assertIn("repo: (not set)", out)
        self.assertIn("Set repo in .claude/metrics.json.", out)

    def test_no_file_exits_1(self):
        code, out, _ = run(config, [], cwd=self.root, env={})
        self.assertEqual(code, 1)
        self.assertIn("Set app, repo, siteUrl, ingestUrl", out)

    def test_bad_fixtures_exit_2_and_name_the_problem(self):
        wanted = {"bad-app-type.json": '"app"', "bad-http.json": "must start with https://", "bad-repo.json": "owner/name"}
        for name, text in wanted.items():
            with self.subTest(name):
                code, _, err = run(config, ["--config", str(FIXTURES / "config" / name)])
                self.assertEqual(code, 2)
                self.assertIn(text, err)

    def test_missing_ingest_fixture_exits_1(self):
        code, out, _ = run(config, ["--config", str(FIXTURES / "config" / "bad-missing-ingest.json")])
        self.assertEqual(code, 1)
        self.assertIn("ingestUrl: (not set)", out)
        self.assertEqual(
            {p.name for p in (FIXTURES / "config").glob("bad-*.json")},
            {"bad-app-type.json", "bad-http.json", "bad-repo.json", "bad-missing-ingest.json"},
        )

    def test_broken_json_exits_2(self):
        self.put("metrics.json", "{nope")
        code, _, err = run(config, [], cwd=self.root, env={})
        self.assertEqual(code, 2)
        self.assertIn("not valid JSON", err)

    def test_project_dir_env_wins(self):
        self.put("metrics.json", (FIXTURES / "config" / "good-2.json").read_text())
        with tempfile.TemporaryDirectory() as elsewhere:
            code, out, _ = run(config, [], cwd=Path(elsewhere), env={"CLAUDE_PROJECT_DIR": str(self.root)})
        self.assertEqual(code, 0, out)

    def test_walks_up_to_the_git_folder(self):
        self.put("metrics.json", (FIXTURES / "config" / "good-2.json").read_text())
        deep = self.root / "a" / "b"
        deep.mkdir(parents=True)
        self.assertEqual(config.load(deep, {})["app"], "Sample app")

    def test_usage_errors(self):
        for argv in (["--config"], ["--config", "a", "b"], ["--bogus"]):
            self.assertEqual(run(config, argv)[0], 2)

    def test_missing_named_file(self):
        code, _, err = run(config, ["--config", "nowhere.json"], cwd=self.root)
        self.assertEqual(code, 2)
        self.assertIn("does not exist", err)

    def test_repo_must_be_owner_slash_name(self):
        for repo in ("../..", "acme/..", "acme/.", "acme_x/app", "acme/app/x", "acme/app\n"):
            with self.subTest(repo=repo):
                code, out, _ = run(config, ["--config", self.write({**GOOD, "repo": repo})])
                self.assertEqual(code, 2, out)

    def test_urls_need_a_host_and_no_user_name(self):
        for url in ("https://", "https://u:SECRET@sample-app.example.com", "https://sample-app.example.com@evil.example",
                    "https://[SECRET]", "https://a[SECRET]", "https://h:SECRET", "https://[::1]:SECRET"):
            with self.subTest(url=url):
                code, _, err = run(config, ["--config", self.write({**GOOD, "siteUrl": url})])
                self.assertEqual(code, 2)
                self.assertNotIn("SECRET", err)

    def test_values_are_one_line(self):
        code, out, err = run(config, ["--config", self.write({**GOOD, "app": "Sample\nrepo: evil/x"})])
        self.assertEqual(code, 2)
        self.assertNotIn("repo: evil", out)
        self.assertIn("one line", err)

    def test_stack_repo_with_a_newline_is_ignored(self):
        self.put("metrics.json", (FIXTURES / "config" / "good-1.json").read_text())
        self.put("stack.json", json.dumps({"repo": "acme/sample-app\nrepo: evil/x"}))
        code, out, _ = run(config, [], cwd=self.root, env={})
        self.assertEqual(code, 1)
        self.assertNotIn("evil", out)

    def test_unknown_key_is_refused(self):
        code, _, err = run(config, ["--config", self.write({**GOOD, "siteURL": "https://sample-app.example.com"})])
        self.assertEqual(code, 2)
        self.assertIn('"siteURL" in', err)


class Finding(unittest.TestCase):
    def rules(self, name):
        return {rule for rule, _ in finding.check((FIXTURES / "finding" / name).read_text())}

    def test_good_fixtures_pass(self):
        for path in sorted((FIXTURES / "finding").glob("good-*.md")):
            with self.subTest(path.name):
                self.assertEqual(finding.check(path.read_text()), [])
                self.assertEqual(run(finding, [str(path)])[0], 0)

    def test_bad_fixtures_fail_on_their_rule(self):
        wanted = {
            "bad-cause.md": {"cause"}, "bad-headings.md": {"headings", "links"}, "bad-limit.md": {"limit"},
            "bad-links.md": {"links"}, "bad-numbers.md": {"numbers"},
        }
        for name, rules in wanted.items():
            with self.subTest(name):
                self.assertEqual(self.rules(name), rules)
        self.assertEqual({p.name for p in (FIXTURES / "finding").glob("bad-*.md")}, set(wanted))

    def test_template_has_the_headings_and_every_cause(self):
        template = (PLUGIN / "skills" / "metrics-read-act" / "templates" / "finding-issue.md").read_text()
        self.assertEqual(re.findall(r"^## (.+)$", template, re.M), finding.HEADINGS)
        for cause in finding.CAUSES:
            self.assertIn(cause, template)
            self.assertIn(cause, (PLUGIN / "skills" / "metrics-read-act" / "references" / "cause.md").read_text())

    def test_exit_codes(self):
        bad = FIXTURES / "finding" / "bad-limit.md"
        code, out, _ = run(finding, [str(bad)])
        self.assertEqual(code, 1)
        self.assertIn("limit:", out)
        self.assertEqual(run(finding, [])[0], 2)
        self.assertEqual(run(finding, ["missing.md"])[0], 2)

    def test_unknown_cause_needs_evidence(self):
        good = (FIXTURES / "finding" / "good-1.md").read_text()
        bare = re.sub(r"(## Likely cause\n).*", r"\1unknown:", good)
        self.assertEqual({rule for rule, _ in finding.check(bare)}, {"cause"})
        explained = re.sub(r"(## Likely cause\n).*", r"\1unknown: the log has no matching step", good)
        self.assertEqual(finding.check(explained), [])


class Wiring(unittest.TestCase):
    def read_act(self):
        return (PLUGIN / "skills/metrics-read-act/SKILL.md").read_text()

    def test_each_skill_names_only_the_plugin_dir(self):
        for name in ("metrics-emit", "metrics-read-act"):
            text = (PLUGIN / "skills" / name / "SKILL.md").read_text()
            self.assertIn("`<plugin dir>` is two folders above this file.", text, name)
            self.assertNotIn("<skill dir>", text, name)

    def test_run_trigger_names_owner_repo_and_workflow(self):
        self.assertRegex(
            " ".join(self.read_act().split()),
            r"`actions_run_trigger` \(`method: run_workflow`, `owner`, `repo` and `workflow_id` from the link, `ref` the default branch\)",
        )

    def test_nothing_wrong_stops_without_an_issue(self):
        self.assertIn("When nothing is a problem, report that with the time checked and stop; open no issue.", self.read_act())

    def test_github_steps_have_a_rest_fallback(self):
        self.assertIn("Codex and cloud sessions without that MCP use `gh api` REST.", " ".join(self.read_act().split()))

    def test_no_tool_outside_the_admin_list(self):
        for path in PLUGIN.rglob("*.md"):
            self.assertNotIn("admin_metrics_series", path.read_text(), str(path))

    def test_readme_says_where_the_values_live(self):
        readme = (PLUGIN.parents[1] / "README.md").read_text()
        section = readme.split("## Metrics", 1)[1].split("\n## ", 1)[0]
        self.assertIn("`.claude/metrics.json`", section)
        self.assertIn("`.claude/agent-kit.json`", section)

    def test_skills_name_existing_scripts_and_templates(self):
        for skill in sorted((PLUGIN / "skills").glob("*/SKILL.md")):
            text = skill.read_text()
            for script in re.findall(r"<plugin dir>/(scripts/[\w.-]+)", text):
                self.assertTrue((PLUGIN / script).is_file(), f"{skill}: {script}")
            for link in re.findall(r"\((references/[\w.-]+|templates/[\w.-]+)\)", text) + re.findall(r"`(templates/[\w.-]+)`", text):
                self.assertTrue((skill.parent / link).is_file(), f"{skill}: {link}")

    def test_claude_code_and_codex_manifests_agree(self):
        claude = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text())
        codex = json.loads((PLUGIN / ".codex-plugin" / "plugin.json").read_text())
        self.assertEqual({k: v for k, v in codex.items() if k != "skills"}, claude)
        self.assertEqual(codex["skills"], "./skills/")

    def test_stack_names_this_repository_as_the_source(self):
        stack = json.loads((PLUGIN.parent / "shaked-stack" / "stack.json").read_text())
        member = next(m for m in stack["members"] if m["name"] == "metrics")
        self.assertEqual(member["source"], "Shaked/ai")
        self.assertNotIn("until they move", json.dumps(member))

    def test_model_call_lines_and_never_list(self):
        skill = PLUGIN / "skills/metrics-emit"
        rollup = (skill / "references/rollup.md").read_text()
        for phrase in ("retries included", "cache", "count each token once", "with the currency",
                       "missing values are unknown"):
            self.assertIn(phrase, rollup)
        self.assertIn("raw prompts and responses", (skill / "SKILL.md").read_text())

    def test_no_host_values_in_skills(self):
        for path in (PLUGIN / "skills").rglob("*.md"):
            text = path.read_text()
            self.assertNotRegex(text, r"CLAUDE_PLUGIN_ROOT|agent-kit|x-thread-draft-tool|#\d{2,}\b", str(path))


if __name__ == "__main__":
    unittest.main()
