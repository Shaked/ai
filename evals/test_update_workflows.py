"""Checks for the reusable workflows in .github/workflows and the two example callers.

Replaces the Workflows class of test_telegram_needs_you.py; the mapping is in the pull request.
Standard library only: no network, no secret. The YAML is read as text; PyYAML, when installed, adds a parse check.
"""

import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import textwrap
import unittest

from test_telegram_needs_you import blocks, code

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
EXAMPLES = ROOT / "plugins" / "owner-updates" / "examples"
SEND, NEEDS = "owner-updates-send.yml", "owner-updates-needs-you.yml"
DISPATCH, LABELS = "notify-dispatch.yml", "notify-labels.yml"
REUSABLE = {name: (WORKFLOWS / name).read_text() for name in (SEND, NEEDS)}
CALLERS = {name: (EXAMPLES / name).read_text() for name in (DISPATCH, LABELS)}
ALL = {**REUSABLE, **CALLERS}
MANIFESTS = [ROOT / "plugins" / "owner-updates" / ".claude-plugin" / "plugin.json",
             ROOT / "plugins" / "owner-updates" / ".codex-plugin" / "plugin.json"]
VERSIONS = {path.parent.name: json.loads(path.read_text())["version"] for path in MANIFESTS}
TAG = "owner-updates-v" + VERSIONS[".claude-plugin"]
READ_SCOPES = {"contents": "read", "issues": "read", "pull-requests": "read", "actions": "read"}
RELAY_SCOPES = {**READ_SCOPES, "actions": "write"}
SECRETS = ["TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "OP_SERVICE_ACCOUNT_TOKEN"]
HOSTILE = ["handoff;id", "1;touch x", "1\n2", "main", "$(touch y)", "`touch z`"]
HOSTILE += ["handoff'\"", "${{ secrets.X }}", "١", "x" * 40, TAG + "\nmain", TAG + ";id", "-x", "--help"]
TEXT_WORD = re.compile(r"\b(title|text|body|line|message|token|chat|log|url|comment)s?\b", re.I)
PINNED = re.compile(r"^Shaked/ai/\.github/workflows/owner-updates-(send|needs-you)\.yml@(owner-updates-v\d+\.\d+\.\d+)$")
RUN_NAME = {
    DISPATCH: "run-name: notify ${{ inputs.kind }}:${{ github.repository }}#${{ inputs.item }}:${{ github.run_id }}",
    LABELS: "run-name: notify needs-you:${{ github.repository }}#"
            "${{ github.event.issue.number || github.event.pull_request.number }}:${{ github.run_id }}",
}
EXPECTED_EVENTS = {SEND: ["workflow_call"], NEEDS: ["workflow_call"], DISPATCH: ["workflow_dispatch"], LABELS: ["issues", "pull_request"]}
RUNNER = "runs-on"
RUNNER_LINE = "runs-on: ${{ fromJSON(inputs.runs-on) }}"
EXPECTED_INPUTS = {SEND: {"kind", "item", "ref", "owner", RUNNER, "vault", "environment"}, NEEDS: {"ref", "label", "owner", RUNNER, "relay"}}
EXPECTED_WITH = {DISPATCH: {"kind", "item", "ref", "owner", "vault", "environment"}, LABELS: {"ref", "label", "owner", "relay"}}
ENVIRONMENT_LINE = "environment: ${{ inputs.environment }}"
RELAY_CALL = ('gh api --method POST "repos/$GITHUB_REPOSITORY/actions/workflows/$RELAY/dispatches" '
              '-f "ref=$MAIN" -f "inputs[kind]=needs-you" -f "inputs[item]=$ITEM"')
CALLEE_FOR = {DISPATCH: SEND, LABELS: NEEDS}


def run_body(text, step):
    """The dedented `run: |` body of the named step."""
    lines = text.splitlines()
    start = lines.index(f"      - name: {step}")
    run = next(i for i in range(start + 1, len(lines)) if lines[i].strip() == "run: |")
    indent = len(lines[run]) - len(lines[run].lstrip())
    body = []
    for raw in lines[run + 1:]:
        if raw.strip() and len(raw) - len(raw.lstrip()) <= indent:
            break
        body.append(raw)
    return textwrap.dedent("\n".join(body)) + "\n"


def checkouts(text):
    """The `with:` text of each checkout step, in order."""
    lines, found = text.splitlines(), []
    for i, raw in enumerate(lines):
        if "- uses: actions/checkout@" in raw:
            indent = len(raw) - len(raw.lstrip())
            block = []
            for nxt in lines[i + 1:]:
                if nxt.strip() and len(nxt) - len(nxt.lstrip()) <= indent:
                    break
                block.append(nxt)
            found.append("\n".join(block))
    return found


def on_events(text):
    return re.findall(r"(?m)^  (\w+):", re.search(r"(?ms)^on:\n(.*?)^permissions:", text).group(1))


def inputs_of(text):
    """(name, description, type) of each input in the on: block."""
    section = re.search(r"(?ms)^    inputs:\n(.*?)^(?:    secrets:|permissions:)", text)
    if not section:
        return []
    return re.findall(r"(?m)^      (\w[\w-]*):\n        description: (.*)\n        required: \w+\n        type: (\w+)", section.group(1))


def with_values(text):
    """(key, value) of each `with:` line, comments removed."""
    section = re.search(r"(?ms)^    with:\n(.*?)(?:^    secrets:|\Z)", text).group(1)
    return [(key, re.sub(r"\s+#.*$", "", value).strip()) for key, value in re.findall(r"(?m)^      ([\w-]+): (.*)$", section)]


class Workflows(unittest.TestCase):
    """Nine checks. Each names the old test(s) it replaces in the mapping table of the pull request."""

    def test_01_triggers_and_layout(self):
        """Replaces: test_both_examples_exist. Also new: the folder layout and the trigger of every file."""
        self.assertEqual(sorted(p.name for p in WORKFLOWS.glob("*.yml")), sorted([SEND, NEEDS, DISPATCH, LABELS, "tests.yml", "plugin-tags.yml"]))
        self.assertEqual(set(CALLERS), {DISPATCH, LABELS})
        for name, text in ALL.items():
            with self.subTest(name=name):
                self.assertEqual(on_events(text), EXPECTED_EVENTS[name])
                self.assertNotRegex(code(text), r"(?m)^\s*schedule:|pull_request_target")
        self.assertEqual(CALLERS[LABELS].count("types: [labeled]"), 2)
        for name, text in CALLERS.items():
            with self.subTest(name=name):
                self.assertEqual(text.count("\njobs:\n"), 1)
                self.assertNotRegex(code(text), r"runs-on|steps:|concurrency")
                self.assertRegex(text, r"(?m)^  notify:\n    uses: Shaked/ai/\.github/workflows/owner-updates-(send|needs-you)\.yml@")
        try:
            import yaml
        except ImportError:
            yaml = None
        if yaml is not None:
            for name, text in ALL.items():
                with self.subTest(name=name, parsed=True):
                    on = yaml.safe_load(text).get(True)
                    self.assertEqual(list(on), EXPECTED_EVENTS[name])

    def test_02_inputs_carry_no_text(self):
        """Replaces: the input rules of test_dispatch_rules. Also new: callers pass only kind, item or literals."""
        for name, text in REUSABLE.items():
            with self.subTest(name=name):
                rows = inputs_of(text)
                self.assertEqual({key for key, _, _ in rows}, EXPECTED_INPUTS[name])
                for key, description, kind in rows:
                    self.assertEqual(kind, "string", key)
                    self.assertIsNone(TEXT_WORD.search(key + " " + description), key)
        self.assertEqual([key for key, _, _ in inputs_of(CALLERS[DISPATCH])], ["kind", "item"])
        for name, text in CALLERS.items():
            with self.subTest(name=name):
                values = with_values(text)
                self.assertEqual({key for key, _ in values}, EXPECTED_WITH[name])
                self.assertEqual({key for key, _ in values}, EXPECTED_INPUTS[CALLEE_FOR[name]] - {RUNNER})
                for key, value in values:
                    expressions = set(re.findall(r"\$\{\{[^}]*\}\}", value))
                    self.assertLessEqual(expressions, {"${{ inputs.kind }}", "${{ inputs.item }}"}, key)

    def test_02b_runner_defaults_to_github(self):
        for name, text in REUSABLE.items():
            with self.subTest(name=name):
                self.assertIn("      runs-on:\n", text)
                self.assertIn("        default: '[\"ubuntu-latest\"]'\n", text)
                self.assertEqual(re.findall(r"(?m)^    runs-on: .*$", text), ["    " + RUNNER_LINE])
        for name, text in CALLERS.items():
            with self.subTest(name=name):
                self.assertNotIn("runs-on", code(text))

    def test_03_secrets_named_never_inherited(self):
        """Also new: each callee declares exactly the two optional secrets; each caller passes them by name."""
        for name, text in REUSABLE.items():
            with self.subTest(name=name):
                if name == NEEDS:
                    self.assertNotRegex(code(text), r"(?m)^    secrets:|TELEGRAM|OP_SERVICE_ACCOUNT_TOKEN")
                    self.assertEqual(set(re.findall(r"secrets\.(\w+)", code(text))), {"GITHUB_TOKEN"})
                    continue
                section = re.search(r"(?ms)^    secrets:\n(.*?)^permissions:", text).group(1)
                self.assertEqual(re.findall(r"(?m)^      (\w+):\n        required: (\w+)", section),
                                 [(secret, "false") for secret in SECRETS])
        self.assertNotRegex(code(CALLERS[LABELS]), r"secrets")
        section = re.search(r"(?ms)^    secrets:\n(.*)", CALLERS[DISPATCH]).group(1)
        self.assertEqual(re.findall(r"(?m)^      (\w+): \$\{\{ secrets\.(\w+) \}\}$", section),
                         [(secret, secret) for secret in SECRETS])
        for name, text in ALL.items():
            with self.subTest(name=name):
                self.assertNotRegex(code(text), r"secrets\s*:\s*inherit")

    def test_04_permissions_read_only(self):
        """Replaces: test_read_only_permissions."""
        for name, text in ALL.items():
            with self.subTest(name=name):
                scopes = re.search(r"^permissions:\n((?:  .*\n)+)", text, re.M).group(1)
                relay = name in (NEEDS, LABELS)
                self.assertEqual(dict(re.findall(r"^  ([\w-]+): (\w+)", scopes, re.M)), RELAY_SCOPES if relay else READ_SCOPES)
                self.assertEqual(text.count("permissions:"), 1)
                self.assertNotIn("id-token", code(text))
                self.assertEqual(len(re.findall(r"\bwrite\b", code(text))), 1 if relay else 0)

    def test_05_no_event_or_input_in_run(self):
        """Replaces: test_event_values_only_in_env and test_shell_values_are_quoted (extended to REF, OWNER_IN, wf)."""
        for name, text in ALL.items():
            for raw, parents in blocks(text):
                stripped = raw.strip()
                if stripped.startswith("#") or not re.search(r"github\.event|inputs\.|github\.head_ref", raw):
                    continue
                with self.subTest(name=name, line=stripped):
                    key = re.match(r"(?:- )?([\w-]+):", stripped).group(1)
                    allowed = (parents[-1:] == ["env"] or key in {"if", "run-name", "group"}
                               or stripped.startswith("ref: ${{ github.event.repository.default_branch }}")
                               or stripped.startswith("ref: ${{ inputs.ref }}") or stripped in (RUNNER_LINE, ENVIRONMENT_LINE)
                               or (name in CALLERS and parents[-1:] == ["with"]))
                    self.assertTrue(allowed)
            for raw, parents in blocks(text):
                if "run" not in parents and not raw.strip().startswith("run:"):
                    continue
                with self.subTest(name=name, run=raw.strip()):
                    self.assertNotIn("${{", raw)
                    bare = re.sub(r"\"(?:[^\"\\]|\\.)*\"|'[^']*'", "", raw)
                    self.assertNotRegex(bare, r"\$\{?(?:TITLE|URL|ITEM|KIND|OWNER|OWNER_IN|REF|title|url|line|decision|found|wf|headline)\b")
                    self.assertNotRegex(raw, r"\beval\b|\bsource\b|GITHUB_OUTPUT|GITHUB_ENV|bash -c|set -x|NOTIFY_DRY_RUN")
                    if raw.strip() == RELAY_CALL:
                        self.assertEqual(name, NEEDS)
                    elif "gh api" in raw:
                        self.assertIn("--method GET", raw)
                        self.assertNotRegex(raw, r"\s-[fFX]\s|--input|--field|--raw-field")

    def test_06_inputs_checked_before_any_checkout(self):
        """Replaces: test_no_pr_code. Also new: exactly two checkouts in each callee, the host first."""
        for name, text in ALL.items():
            with self.subTest(name=name):
                self.assertNotRegex(code(text), r"head_ref|refs/pull|pull_request\.head|merge_commit_sha|\.sha\b")
        for name, text in REUSABLE.items():
            with self.subTest(name=name):
                self.assertLess(text.index("- name: Check inputs"), text.index("actions/checkout@"))
                found = checkouts(text)
                self.assertEqual(len(found), 2)
                host, shaikai = found
                self.assertIn("ref: ${{ github.event.repository.default_branch }}", host)
                self.assertNotIn("repository:", host)
                self.assertIn("persist-credentials: false", host)
                self.assertIn("repository: Shaked/ai", shaikai)
                self.assertIn("ref: ${{ inputs.ref }}", shaikai)
                self.assertIn("path: .owner-updates", shaikai)
                self.assertIn("sparse-checkout: plugins/owner-updates/skills/owner-updates", shaikai)
                self.assertIn("persist-credentials: false", shaikai)
        for name, text in CALLERS.items():
            with self.subTest(name=name):
                self.assertNotIn("actions/checkout", code(text))

    def test_07_pinned_by_tag_and_sha(self):
        """Replaces: test_actions_pinned. Also new: each caller's uses: names the tag, which equals with: ref and the manifests."""
        self.assertEqual(len(set(VERSIONS.values())), 1)
        for name, text in REUSABLE.items():
            for ref, comment in re.findall(r"uses:\s*(\S+)(.*)", text):
                with self.subTest(name=name, ref=ref):
                    self.assertRegex(ref, r"^[\w.-]+/[\w.-]+@[0-9a-f]{40}$")
                    self.assertRegex(comment, r"#\s*v\d")
        for name, text in CALLERS.items():
            with self.subTest(name=name):
                match = PINNED.match(re.search(r"(?m)^    uses: (\S+)$", text).group(1))
                self.assertIsNotNone(match)
                self.assertEqual(f"owner-updates-{match.group(1)}.yml", CALLEE_FOR[name])
                self.assertEqual(match.group(2), TAG)
                self.assertEqual(re.search(r"(?m)^      ref: (\S+)", text).group(1), TAG)

    def test_08_hostile_inputs_fail_closed(self):
        """Runs each "Check inputs" block with hostile values: each exits 1, prints no value and creates no file."""
        def run(script, overrides):
            env = {"PATH": os.environ.get("PATH", ""), "GITHUB_REPOSITORY": "example/shop",
                   "GITHUB_WORKFLOW_REF": "example/shop/.github/workflows/notify-dispatch.yml@refs/heads/main",
                   "KIND": "handoff", "ITEM": "1", "REF": TAG, "OWNER_IN": "", "RELAY": "notify-dispatch.yml"}
            env.update(overrides)
            with tempfile.TemporaryDirectory() as scripts, tempfile.TemporaryDirectory() as work:
                path = Path(scripts) / "check.sh"
                path.write_text(script)
                proc = subprocess.run(["bash", "-e", str(path)], cwd=work, env=env, capture_output=True, text=True, timeout=30)
                return proc.returncode, proc.stdout + proc.stderr, sorted(os.listdir(work))

        for name, text in REUSABLE.items():
            script = run_body(text, "Check inputs")
            with self.subTest(name=name, case="valid"):
                self.assertEqual(run(script, {}), (0, "", []))
            with self.subTest(name=name, case="full commit"):
                self.assertEqual(run(script, {"REF": "0123456789abcdef0123456789abcdef01234567"}), (0, "", []))
            for short in ("0123456789abcdef", "0123456789ABCDEF0123456789abcdef01234567", "g" * 40):
                with self.subTest(name=name, ref=short):
                    self.assertEqual(run(script, {"REF": short})[0], 1)
            fields = ["KIND", "ITEM", "REF", "OWNER_IN"] if name == SEND else ["REF", "OWNER_IN", "RELAY"]
            for field in fields:
                for value in HOSTILE:
                    if field == "OWNER_IN" and value == "main":
                        continue  # a valid login, so not hostile in this field
                    with self.subTest(name=name, field=field, value=value):
                        code_, output, files = run(script, {field: value})
                        self.assertEqual(code_, 1)
                        self.assertEqual(files, [])
                        self.assertNotIn(value, output)
            for ref in ("evil/app/.github/workflows/notify-dispatch.yml@refs/heads/main",
                        "example/shop/.github/workflows/$(touch y).yml@refs/heads/main"):
                with self.subTest(name=name, workflow_ref=ref):
                    code_, output, files = run(script, {"GITHUB_WORKFLOW_REF": ref})
                    self.assertEqual((code_, files), (1, []))
                    self.assertNotIn("touch", output)

    def test_08b_vault_is_read_on_the_default_branch_only(self):
        send = REUSABLE[SEND]
        body = run_body(send, "Read the item and send")
        self.assertIn('"push@$MAIN_REF"|"schedule@$MAIN_REF"|"workflow_dispatch@$MAIN_REF")', body)
        self.assertIn("MAIN_REF: refs/heads/${{ github.event.repository.default_branch }}", send)
        self.assertIn("READS_VAULT: ${{ inputs.vault != '' && secrets.OP_SERVICE_ACCOUNT_TOKEN != '' }}", send)
        self.assertLess(body.index("unset OP_SERVICE_ACCOUNT_TOKEN"), body.index("gh api"))
        self.assertLess(body.index("unset OP_SERVICE_ACCOUNT_TOKEN"), body.index("python3"))
        self.assertEqual(body.count("::add-mask::"), 2)
        self.assertNotIn("OP_SERVICE_ACCOUNT_TOKEN", REUSABLE[NEEDS])
        script = ROOT / "plugins" / "owner-updates" / "skills" / "owner-updates" / "scripts" / "vault.sh"
        for fields, expected in (('[{"type":"CONCEALED","value":"abc123"}]', (0, "abc123\n")),
                                 ('[{"type":"CONCEALED","value":"abc123"},{"type":"CONCEALED","value":"zzz999"}]', (1, "")),
                                 ('[{"type":"CONCEALED","value":"abc 123"}]', (1, "")), ('[]', (1, ""))):
            with self.subTest(fields=fields), tempfile.TemporaryDirectory() as bin_dir:
                op = Path(bin_dir) / "op"
                op.write_text("#!/bin/sh\nprintf '%s' '{\"fields\":" + fields + "}'\n")
                op.chmod(0o755)
                env = {"PATH": bin_dir + os.pathsep + os.environ.get("PATH", ""), "OP_SERVICE_ACCOUNT_TOKEN": "stand-in"}
                proc = subprocess.run(["bash", str(script), "A vault", "ITEM"], env=env, capture_output=True, text=True, timeout=30)
                self.assertEqual((proc.returncode, proc.stdout), expected)
                self.assertNotRegex(proc.stderr, "abc|zzz")
        proc = subprocess.run(["bash", str(script), "A vault", "ITEM"], env={"PATH": os.environ.get("PATH", "")},
                              capture_output=True, text=True, timeout=30)
        self.assertEqual((proc.returncode, proc.stdout), (1, ""))

    def test_09_kept_rules(self):
        """Replaces: test_labels_rules, test_dispatch_rules and test_run_name_matches_notify_key."""
        for name, text in CALLERS.items():
            with self.subTest(name=name):
                run_name = re.search(r"(?m)^run-name: .*$", text).group(0)
                self.assertEqual(run_name, RUN_NAME[name])
                self.assertTrue(run_name.endswith(":${{ github.run_id }}"))
        for name, text in REUSABLE.items():
            with self.subTest(name=name):
                self.assertIn("dir=.owner-updates/plugins/owner-updates/skills/owner-updates/scripts", text)
                self.assertNotIn("NOTIFY_WORKFLOW_FILE: notify", text)
                if name == NEEDS:
                    self.assertNotIn("notify.py", text)
                    continue
                self.assertIn("KEY_ID: ${{ github.run_id }}", text)
                self.assertIn('--comment-id="$KEY_ID"', text)
                self.assertIn('NOTIFY_FAIL_ON_ERROR: "1"', text)
                self.assertIn('export NOTIFY_WORKFLOW_FILE="${wf##*/}"', text)
        send, needs = REUSABLE[SEND], REUSABLE[NEEDS]
        self.assertIn('[[ "$ITEM" =~ ^[0-9]{1,9}$ ]]', send)
        self.assertIn('case "$KIND" in handoff|incident|status|needs-you)', send)
        self.assertIn("Comment text is data", send)
        self.assertIn('elif .pull_request and .state == "closed" then "closed-pr"', send)
        self.assertRegex(send, r'closed-pr\) echo "skip [^"]*"; exit 0 ;;')
        self.assertIn('--line="$line" --headline-key="$headline" --comment-id="$KEY_ID"', send)
        condition = re.search(r"(?m)^    if: (.*)$", needs).group(1)
        for part in ("github.event.label.name == inputs.label",
                     "github.event.sender.login == (inputs.owner || github.repository_owner)",
                     "github.event_name == 'issues'", "github.event_name == 'pull_request'",
                     "github.event.action == 'labeled'"):
            self.assertIn(part, condition)
        self.assertRegex(needs, r"group: notify-labels-\$\{\{ github\.event\.issue\.number \|\| "
                                r"github\.event\.pull_request\.number \}\}-owner\n\s+cancel-in-progress: true")
        self.assertIn('needs_you.py" --repo="$GITHUB_REPOSITORY" --item="$ITEM" --owner="$OWNER" --wait', needs)
        self.assertIn(RELAY_CALL, needs)
        self.assertEqual(needs.count("gh api"), 1)
        self.assertIn('needs_you.py" --repo="$GITHUB_REPOSITORY" --item="$ITEM" --owner="$OWNER")', send)
        self.assertIn("options: [handoff, incident, status, needs-you]", CALLERS[DISPATCH])
        self.assertRegex(CALLERS[DISPATCH], r"(?m)^  workflow_dispatch:")
        self.assertIn("label: owner  # equal to telegram.labels.needsYou", CALLERS[LABELS])
        self.assertRegex(needs, r"label:\n        description: Equal to telegram.labels.needsYou\n"
                                r"        required: false\n        type: string\n        default: owner\n")
        for text in CALLERS.values():
            self.assertIn('owner: ""  # organization repository: your login', text)
