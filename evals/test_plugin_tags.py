"""scripts/plugin-tags.py and .github/workflows/plugin-tags.yml: plan, bad input, existing tags, workflow text.

Offline: no GitHub call is made. The REST layer is tested with urlopen replaced; the git source runs on a
throwaway repository in a temporary directory.
"""

import importlib.util
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from unittest import mock
import urllib.error

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("plugin_tags", ROOT / "scripts" / "plugin-tags.py")
tags = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(tags)
WORKFLOW = (ROOT / ".github" / "workflows" / "plugin-tags.yml").read_text()
AGENTS = (ROOT / "AGENTS.md").read_text()
SHA1, SHA2 = "1" * 40, "2" * 40
ZERO = "0" * 40


class FakeSource:
    """manifests: {(sha, plugin): version-or-raw-text}."""

    def __init__(self, manifests):
        self.manifests = manifests

    def plugins(self, sha):
        return sorted({plugin for (at, plugin) in self.manifests if at == sha})

    def manifest(self, sha, plugin):
        value = self.manifests.get((sha, plugin))
        if value is None:
            return None
        return value if value.startswith("{") else json.dumps({"name": plugin, "version": value})


class FakeRefs:
    """An in-memory tag store that records every create."""

    def __init__(self, existing=None, fail_read_back=False):
        self.store = dict(existing or {})
        self.created = []
        self.fail_read_back = fail_read_back

    def get(self, tag):
        return self.store.get(tag)

    def create(self, tag, sha):
        self.created.append((tag, sha))
        self.store[tag] = ZERO if self.fail_read_back else sha


class PlanTest(unittest.TestCase):
    def test_push_tags_each_version_the_merge_raised(self):
        source = FakeSource({
            (SHA1, "alpha"): "0.1.0", (SHA1, "beta"): "0.1.0",
            (SHA2, "alpha"): "0.2.0", (SHA2, "beta"): "0.1.0", (SHA2, "gamma"): "1.0.0",
        })
        self.assertEqual(tags.plan(source, SHA2, before=SHA1), ["alpha-v0.2.0", "gamma-v1.0.0"])

    def test_push_with_nothing_raised_plans_nothing(self):
        source = FakeSource({(SHA1, "alpha"): "0.1.0", (SHA2, "alpha"): "0.1.0"})
        self.assertEqual(tags.plan(source, SHA2, before=SHA1), [])

    def test_push_with_zero_before_tags_every_plugin(self):
        source = FakeSource({(SHA2, "alpha"): "0.1.0", (SHA2, "beta"): "0.3.1"})
        self.assertEqual(tags.plan(source, SHA2, before=ZERO), ["alpha-v0.1.0", "beta-v0.3.1"])

    def test_dispatch_tags_only_the_named_plugin_even_when_unchanged(self):
        source = FakeSource({(SHA1, "alpha"): "0.1.0", (SHA1, "beta"): "0.1.0"})
        self.assertEqual(tags.plan(source, SHA1, plugin="alpha"), ["alpha-v0.1.0"])

    def test_dispatch_for_a_plugin_missing_at_that_commit_fails(self):
        source = FakeSource({(SHA1, "alpha"): "0.1.0"})
        with self.assertRaisesRegex(tags.TagError, "no .*plugin.json at"):
            tags.plan(source, SHA1, plugin="beta")

    def test_real_git_history_gives_the_same_plan(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first = self.commit(root, {"alpha": "0.1.0", "beta": "0.1.0"}, "first")
            second = self.commit(root, {"alpha": "0.2.0", "beta": "0.1.0", "gamma": "1.0.0"}, "second")
            source = tags.GitSource(root)
            self.assertEqual(tags.plan(source, second, before=first), ["alpha-v0.2.0", "gamma-v1.0.0"])
            self.assertEqual(tags.plan(source, first, before=ZERO), ["alpha-v0.1.0", "beta-v0.1.0"])

    @staticmethod
    def commit(root, versions, message):
        for plugin, version in versions.items():
            path = root / "plugins" / plugin / ".claude-plugin"
            path.mkdir(parents=True, exist_ok=True)
            (path / "plugin.json").write_text(json.dumps({"name": plugin, "version": version}))
        if not (root / ".git").exists():
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        subprocess.run(["git", "add", "-A"], cwd=root, check=True)
        subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false",
             "commit", "-q", "-m", message], cwd=root, check=True)
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=True).stdout.strip()


class BadInputTest(unittest.TestCase):
    def test_bad_shas_are_refused(self):
        source = FakeSource({})
        for bad in ("main", "", "A" * 40, "1" * 39, "1" * 41, "g" * 40, "1" * 40 + "\n", None):
            with self.subTest(sha=bad):
                with self.assertRaisesRegex(tags.TagError, "bad sha"):
                    tags.plan(source, bad, plugin="alpha")

    def test_bad_before_is_refused(self):
        with self.assertRaisesRegex(tags.TagError, "bad sha"):
            tags.plan(FakeSource({}), SHA1, before="not-a-sha")

    def test_bad_plugin_names_are_refused(self):
        source = FakeSource({(SHA1, "alpha"): "0.1.0"})
        for bad in ("../alpha", "Alpha", "a b", "alpha;id", "-alpha", "a" * 65, "alpha/beta"):
            with self.subTest(plugin=bad):
                with self.assertRaisesRegex(tags.TagError, "bad plugin name"):
                    tags.plan(source, SHA1, plugin=bad)

    def test_bad_versions_are_refused(self):
        for bad in ("1.0", "v1.0.0", "1.0.0-rc1", "1.0.0.0", "", 3):
            with self.subTest(version=bad):
                with self.assertRaisesRegex(tags.TagError, "bad version"):
                    tags.tag_name("alpha", bad)

    def test_manifest_without_a_version_is_refused(self):
        source = FakeSource({(SHA1, "alpha"): '{"name": "alpha"}', (SHA1, "beta"): "{not json"})
        with self.assertRaisesRegex(tags.TagError, "alpha.*has no version"):
            tags.plan(source, SHA1, plugin="alpha")
        with self.assertRaisesRegex(tags.TagError, "beta.*has no version"):
            tags.plan(source, SHA1, plugin="beta")

    def test_push_or_dispatch_must_say_which(self):
        with self.assertRaisesRegex(tags.TagError, "set TAG_PLUGIN"):
            tags.plan(FakeSource({}), SHA1)


class ApplyTest(unittest.TestCase):
    def test_a_tag_already_at_the_same_sha_is_skipped(self):
        refs = FakeRefs({"alpha-v0.2.0": SHA2})
        self.assertEqual(tags.apply(["alpha-v0.2.0"], SHA2, refs), [("alpha-v0.2.0", "skipped")])
        self.assertEqual(refs.created, [])

    def test_a_tag_at_another_sha_fails_and_nothing_is_created(self):
        refs = FakeRefs({"beta-v0.2.0": SHA1})
        with self.assertRaisesRegex(tags.TagError, "already points at"):
            tags.apply(["alpha-v0.2.0", "beta-v0.2.0"], SHA2, refs)
        self.assertEqual(refs.created, [], "a conflict must stop before the first create")

    def test_new_tags_are_created_and_read_back(self):
        refs = FakeRefs()
        self.assertEqual(
            tags.apply(["alpha-v0.2.0", "gamma-v1.0.0"], SHA2, refs),
            [("alpha-v0.2.0", "created"), ("gamma-v1.0.0", "created")])
        self.assertEqual(refs.created, [("alpha-v0.2.0", SHA2), ("gamma-v1.0.0", SHA2)])

    def test_a_read_back_that_differs_fails(self):
        with self.assertRaisesRegex(tags.TagError, "read back"):
            tags.apply(["alpha-v0.2.0"], SHA2, FakeRefs(fail_read_back=True))

    def test_no_tags_means_no_writes(self):
        refs = FakeRefs()
        self.assertEqual(tags.apply([], SHA2, refs), [])
        self.assertEqual(refs.created, [])


class GitHubRefsTest(unittest.TestCase):
    @staticmethod
    def response(status, body=b""):
        reply = mock.MagicMock()
        reply.__enter__.return_value.status = status
        reply.__enter__.return_value.read.return_value = body
        return reply

    def test_get_reads_the_sha_and_404_means_missing(self):
        refs = tags.GitHubRefs("owner/repo", "token")
        with mock.patch("urllib.request.urlopen", return_value=self.response(200, b'{"object": {"sha": "%s"}}' % SHA2.encode())) as call:
            self.assertEqual(refs.get("alpha-v0.2.0"), SHA2)
            request = call.call_args.args[0]
            self.assertEqual(request.full_url, "https://api.github.com/repos/owner/repo/git/ref/tags/alpha-v0.2.0")
        missing = urllib.error.HTTPError("u", 404, "Not Found", {}, None)
        with mock.patch("urllib.request.urlopen", side_effect=missing):
            self.assertIsNone(refs.get("alpha-v0.2.0"))

    def test_a_ref_read_other_than_200_or_404_raises(self):
        refs = tags.GitHubRefs("owner/repo", "token")
        for status in (403, 500):
            failure = urllib.error.HTTPError("u", status, "failed", {}, None)
            with self.subTest(status=status), mock.patch("urllib.request.urlopen", side_effect=failure):
                with self.assertRaisesRegex(tags.TagError, f"HTTP {status}"):
                    refs.get("alpha-v0.2.0")

    def test_create_posts_a_tag_ref_and_refuses_other_statuses(self):
        refs = tags.GitHubRefs("owner/repo", "token")
        with mock.patch("urllib.request.urlopen", return_value=self.response(201)) as call:
            refs.create("alpha-v0.2.0", SHA2)
            request = call.call_args.args[0]
            self.assertEqual(request.get_method(), "POST")
            self.assertEqual(request.full_url, "https://api.github.com/repos/owner/repo/git/refs")
            self.assertEqual(json.loads(request.data), {"ref": "refs/tags/alpha-v0.2.0", "sha": SHA2})
        rejected = urllib.error.HTTPError("u", 422, "Unprocessable", {}, None)
        with mock.patch("urllib.request.urlopen", side_effect=rejected):
            with self.assertRaisesRegex(tags.TagError, "HTTP 422"):
                refs.create("alpha-v0.2.0", SHA2)


class MainTest(unittest.TestCase):
    SOURCE = FakeSource({(SHA1, "alpha"): "0.1.0", (SHA2, "alpha"): "0.2.0"})

    def run_main(self, environ, refs=None):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch("sys.stderr", err):
            code = tags.main(["--dry-run"] if refs == "dry" else [], environ=environ, source=self.SOURCE,
                             refs=None if refs == "dry" else refs, out=out)
        return code, out.getvalue(), err.getvalue()

    def test_dry_run_prints_the_plan_and_needs_no_token(self):
        code, out, err = self.run_main({"TAG_SHA": SHA2, "TAG_BEFORE": SHA1}, refs="dry")
        self.assertEqual((code, out, err), (0, f"alpha-v0.2.0 {SHA2}\n", ""))

    def test_apply_prints_each_state(self):
        refs = FakeRefs({"alpha-v0.2.0": SHA2})
        code, out, err = self.run_main({"TAG_SHA": SHA2, "TAG_BEFORE": SHA1}, refs=refs)
        self.assertEqual((code, out), (0, f"alpha-v0.2.0 {SHA2} skipped\n"))

    def test_apply_without_a_token_fails_before_any_call(self):
        code, out, err = self.run_main({"TAG_SHA": SHA2, "TAG_BEFORE": SHA1})
        self.assertEqual(code, 1)
        self.assertIn("GITHUB_TOKEN", err)

    def test_bad_input_exits_one_with_the_reason(self):
        code, out, err = self.run_main({"TAG_SHA": "nope", "TAG_PLUGIN": "alpha"}, refs="dry")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("bad sha", err)


class WorkflowTextTest(unittest.TestCase):
    def top_permissions(self):
        block = WORKFLOW.split("\npermissions:\n", 1)[1].split("\n\n", 1)[0]
        return [line.strip() for line in block.splitlines()]

    def test_only_contents_write_is_granted(self):
        self.assertEqual(WORKFLOW.count("permissions:"), 1, "one permissions block, at the top")
        self.assertEqual(self.top_permissions(), ["contents: write"])

    def test_triggers_are_exactly_push_to_main_and_dispatch(self):
        block = WORKFLOW.split("\non:\n", 1)[1].split("\npermissions:", 1)[0]
        self.assertEqual(re.findall(r"(?m)^  (\w+):", block), ["push", "workflow_dispatch"])
        self.assertIn("    branches: [main]", block)
        self.assertNotIn("pull_request", WORKFLOW)

    def test_no_concurrency_group_drops_queued_runs(self):
        self.assertNotIn("concurrency:", WORKFLOW)

    def test_triggers_are_the_main_push_and_a_dispatch_with_sha_and_plugin(self):
        self.assertIn("branches: [main]", WORKFLOW)
        self.assertIn('"plugins/*/.claude-plugin/plugin.json"', WORKFLOW)
        self.assertIn('"plugins/*/.codex-plugin/plugin.json"', WORKFLOW)
        self.assertRegex(WORKFLOW, r"workflow_dispatch:\n    inputs:\n      sha:")
        self.assertRegex(WORKFLOW, r"      plugin:\n        description: [^\n]+\n        required: true")

    def test_inputs_reach_the_shell_only_through_env(self):
        for line in WORKFLOW.splitlines():
            if "${{" in line and not line.lstrip().startswith("#"):
                self.assertRegex(line, r"^\s+[A-Z_]+: \$\{\{ [^}]+ \}\}$", line)

    def test_no_run_line_expands_an_expression_or_pushes(self):
        run = WORKFLOW.split("run: |", 1)[1]
        self.assertNotIn("${{", run)
        self.assertNotRegex(WORKFLOW, r"\bgit (push|tag)\b")
        self.assertIn("python3 scripts/plugin-tags.py", run)

    def test_checkout_is_pinned_to_a_full_sha_with_history(self):
        self.assertRegex(WORKFLOW, r"actions/checkout@[0-9a-f]{40} # v\d+")
        self.assertIn("fetch-depth: 0", WORKFLOW)
        self.assertIn("persist-credentials: false", WORKFLOW)

    def test_agents_rule_is_on_the_books(self):
        self.assertIn("Never push a tag: merge the version; the workflow tags it; read it back.", AGENTS)


if __name__ == "__main__":
    unittest.main()
