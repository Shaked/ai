"""setup defaults: defaults.py check prints ok, missing, manual, skip or except for each default of a host."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "plugins" / "shaked-stack" / "skills" / "setup" / "scripts" / "defaults.py"
SHA = "a" * 40

DEFAULTS = {
    "schema": 1,
    "exceptionsFile": ".github/shared.json",
    "defaults": [
        {"id": "docs", "checks": [{"file": "README.md", "contains": ["Install"]}]},
        {"id": "config", "checks": [{"json": "app.json", "keys": {"a.on": True, "a.name": None}}]},
        {"id": "runner", "when": {"private": True, "exists": [".github/workflows/*.yml"]},
         "checks": [{"workflows": "runs-on", "value": "[self-hosted, mine]"}]},
        {"id": "safety", "when": {"exists": [".github/workflows/*.yml"]},
         "checks": [{"workflows": "pinned-actions"}, {"workflows": "permissions"}, {"workflows": "no-pull-request-target"},
                    {"workflows": "checkout-without-credentials"}, {"workflows": "secrets", "value": ["VAULT_TOKEN"]}]},
        {"id": "merge", "checks": [{"setting": "allow_squash_merge", "is": False}]},
        {"id": "branch", "checks": [{"manual": "main is protected."}]},
    ],
}

GOOD_WORKFLOW = f"""name: ci
on:
  push:
permissions:
  contents: read
jobs:
  test:
    runs-on: [self-hosted, mine]
    steps:
      - uses: actions/checkout@{SHA} # v4
        with:
          persist-credentials: false
      - uses: owner/own-action@main
      - uses: ./.github/actions/local
      - run: echo "$T"
        env:
          T: ${{{{ secrets.VAULT_TOKEN }}}}
          G: ${{{{ secrets.GITHUB_TOKEN }}}}
  call:
    strategy:
      matrix:
        runs-on: ['["macos-latest"]']
    uses: owner/shared/.github/workflows/x.yml@v1
    with:
      runs-on: ubuntu-latest
"""

CALLED_WORKFLOW = """name: called
on:
  pull_request:  # never pull_request_target
  workflow_call:
    inputs:
      runs-on:
        type: string
permissions:
  contents: read
jobs:
  work:
    runs-on: ${{ fromJSON(inputs.runs-on) }}
    steps:
      - run: true
"""

BAD_WORKFLOW = """name: bad
on:
  pull_request_target:
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - name: Check out
        uses: actions/checkout@v4
      - uses: actions/checkout@v4
        with:
          persist-credentials: true
      # uses: commented/out@v1
      - run: echo ${{ secrets.OTHER_KEY }} ${{ secrets['BRACKET_KEY'] }}
  block:
    runs-on:
      - self-hosted
      - other
    steps:
      - run: true
  block_ok:
    runs-on:
      - self-hosted
      - mine
    steps:
      - run: true
"""


class DefaultsCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.host = self.dir / "host"
        (self.host / ".github" / "workflows").mkdir(parents=True)
        self.write("README.md", "Install it.")
        self.write("app.json", json.dumps({"a": {"on": True, "name": "x"}}))
        self.write(".github/workflows/ci.yml", GOOD_WORKFLOW)
        self.defaults = self.dir / "defaults.json"
        self.defaults.write_text(json.dumps(DEFAULTS))
        self.repo = self.dir / "repo.json"
        self.settings(private=True, allow_squash_merge=False)

    def write(self, name, text):
        path = self.host / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def settings(self, **values):
        self.repo.write_text(json.dumps({"owner": {"login": "Owner"}, **values}))

    def run_check(self, repo_json=True):
        args = [sys.executable, "-I", str(SCRIPT), "check", "--defaults", str(self.defaults), "--root", str(self.host)]
        if repo_json:
            args += ["--repo-json", str(self.repo)]
        done = subprocess.run(args, capture_output=True, text=True)
        return done.returncode, done.stdout.splitlines()

    def test_a_host_with_every_default_passes(self):
        code, lines = self.run_check()
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["ok docs", "ok config", "ok runner", "ok safety", "ok merge", "manual branch: main is protected."])

    def test_inputs_matrix_keys_and_comments_are_not_judged(self):
        self.write(".github/workflows/called.yml", CALLED_WORKFLOW)
        code, lines = self.run_check()
        self.assertEqual(code, 0, lines)
        self.assertIn("ok runner", lines)
        self.assertIn("ok safety", lines)

    def test_a_secret_passed_by_the_caller_is_not_a_stored_one(self):
        self.write(".github/workflows/reusable.yml", """name: reusable
on:
  workflow_call:
    inputs:
      ref:
        type: string
    secrets:
      PASSED_KEY:
        required: false
permissions:
  contents: read
jobs:
  work:
    runs-on: [self-hosted, mine]
    steps:
      - run: true
        env:
          A: ${{ secrets.PASSED_KEY }}
          B: ${{ secrets.STORED_KEY }}
    secrets:
      NOT_DECLARED: x
""")
        code, lines = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("missing safety: reusable.yml reads the stored secret STORED_KEY", lines)
        self.assertNotIn("missing safety: reusable.yml reads the stored secret PASSED_KEY", lines)

    def test_a_job_named_workflow_call_does_not_hide_a_stored_secret(self):
        self.write(".github/workflows/caller.yml", """name: caller
on:
  push:
permissions:
  contents: read
jobs:
  workflow_call:
    uses: ./.github/workflows/reusable.yml
    secrets:
      DEPLOY_KEY: ${{ secrets.DEPLOY_KEY }}
""")
        code, lines = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("missing safety: caller.yml reads the stored secret DEPLOY_KEY", lines)

    def test_uneven_indentation_and_a_hash_inside_a_value_are_judged(self):
        self.write(
            ".github/workflows/odd.yml",
            "name: odd\non: push\npermissions: {}\njobs:\n    build:\n      runs-on: ubuntu-latest\n      steps:\n"
            "        - run: echo \"start # ${{ secrets.QUOTED_KEY }}\"\n"
            "        - run: echo start # ${{ secrets.BLOCK_KEY }}\n",
        )
        code, lines = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("missing runner: odd.yml runs on ubuntu-latest", lines)
        self.assertIn("missing safety: odd.yml reads the stored secret QUOTED_KEY", lines)
        self.assertIn("missing safety: odd.yml reads the stored secret BLOCK_KEY", lines)

    def test_missing_files_keys_and_settings(self):
        self.write("README.md", "Nothing.")
        self.write("app.json", json.dumps({"a": {"on": False}}))
        self.settings(private=True, allow_squash_merge=True)
        code, lines = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("missing docs: README.md does not contain Install", lines)
        self.assertIn("missing config: app.json: a.on is not true", lines)
        self.assertIn("missing config: app.json has no a.name", lines)
        self.assertIn("missing merge: the setting allow_squash_merge is not false", lines)
        (self.host / "README.md").unlink()
        self.assertIn("missing docs: README.md does not exist", self.run_check()[1])

    def test_workflow_rules(self):
        self.write(".github/workflows/bad.yml", BAD_WORKFLOW)
        code, lines = self.run_check()
        self.assertEqual(code, 1)
        self.assertEqual([line for line in lines if "ci.yml" in line], [])
        for wanted in (
            "missing runner: bad.yml runs on ubuntu-latest",
            "missing safety: bad.yml uses actions/checkout@v4 without a full commit id",
            "missing safety: bad.yml sets no permissions at the top",
            "missing safety: bad.yml starts on pull_request_target",
            "missing safety: bad.yml checks out and keeps the credentials",
            "missing safety: bad.yml reads the stored secret OTHER_KEY",
            "missing safety: bad.yml reads the stored secret BRACKET_KEY",
            "missing runner: bad.yml runs on [self-hosted, other]",
        ):
            self.assertIn(wanted, lines)
        self.assertEqual([line for line in lines if "commented" in line], [])
        self.assertEqual(len([line for line in lines if line.startswith("missing runner:")]), 2)

    def test_a_named_repository_of_the_owner_is_pinned_by_commit_too(self):
        data = json.loads(json.dumps(DEFAULTS))
        data["defaults"][3]["checks"][0] = {"workflows": "pinned-actions", "value": ["Owner/shared"]}
        self.defaults.write_text(json.dumps(data))
        self.write(".github/workflows/call.yml", f"""name: call
on:
  push:
permissions:
  contents: read
jobs:
  by-tag:
    uses: owner/shared/.github/workflows/send.yml@v1.2.3
  by-commit:
    uses: Owner/shared/.github/workflows/send.yml@{"a" * 40} # v1.2.3
  other:
    uses: owner/other/.github/workflows/send.yml@main
""")
        code, lines = self.run_check()
        self.assertEqual(code, 1)
        self.assertEqual([line for line in lines if "call.yml" in line],
                         ["missing safety: call.yml uses owner/shared/.github/workflows/send.yml@v1.2.3 without a full commit id"])

    def test_when_skips_and_asks(self):
        self.settings(private=False, allow_squash_merge=False)
        self.assertIn("skip runner: the repository is public", self.run_check()[1])
        lines = self.run_check(repo_json=False)[1]
        self.assertIn("missing safety: ci.yml uses owner/own-action@main without a full commit id", lines)
        self.assertIn("manual runner: pass --repo-json to say if the repository is private", lines)
        self.assertIn("manual merge: the setting allow_squash_merge must be false", lines)
        (self.host / ".github" / "workflows" / "ci.yml").unlink()
        self.assertIn("skip safety: no .github/workflows/*.yml", self.run_check()[1])

    def test_when_any_applies_with_one_of_the_files(self):
        app = {"id": "app", "when": {"any": ["fly.toml", "vercel.json"]}, "checks": [{"file": "docs/look.md"}]}
        self.defaults.write_text(json.dumps({**DEFAULTS, "defaults": [app]}))
        self.assertEqual(self.run_check(), (0, ["skip app: none of fly.toml, vercel.json"]))
        self.write("vercel.json", "{}")
        self.assertEqual(self.run_check(), (1, ["missing app: docs/look.md does not exist"]))
        self.write("docs/look.md", "Look.")
        self.assertEqual(self.run_check(), (0, ["ok app"]))

    def test_an_exception_needs_a_known_id_and_a_reason(self):
        self.write("README.md", "Nothing.")
        self.write(".github/shared.json", json.dumps({"except": {"docs": "No install step here, 2026-01-01."}}))
        code, lines = self.run_check()
        self.assertEqual(code, 0)
        self.assertIn("except docs: No install step here, 2026-01-01.", lines)
        for bad, wanted in (
            ({"except": {"nope": "A long enough reason."}}, "names an unknown default: nope"),
            ({"except": {"docs": "no"}}, "gives no reason for docs"),
            ({"skip": []}, "needs an object named except"),
        ):
            self.write(".github/shared.json", json.dumps(bad))
            code, lines = self.run_check()
            self.assertEqual(code, 2)
            self.assertEqual(len(lines), 1)
            self.assertTrue(lines[0].startswith("ERR:defaults ") and wanted in lines[0], lines)

    def test_a_bad_defaults_file_is_an_error(self):
        for bad in ("{", json.dumps({"schema": 2, "defaults": []}),
                    json.dumps({**DEFAULTS, "exceptionsFile": "../x.json"}),
                    json.dumps({**DEFAULTS, "defaults": [{"id": "x", "checks": [{"workflows": "no-such-rule"}]}]}),
                    json.dumps({**DEFAULTS, "defaults": [{"id": "x", "checks": [{"other": 1}]}]})):
            self.defaults.write_text(bad)
            code, lines = self.run_check()
            self.assertEqual(code, 2, bad)
            self.assertTrue(lines[0].startswith("ERR:defaults "), lines)

    def test_the_check_writes_nothing(self):
        before = sorted(str(path) for path in self.host.rglob("*"))
        self.run_check()
        self.assertEqual(before, sorted(str(path) for path in self.host.rglob("*")))


if __name__ == "__main__":
    unittest.main()
