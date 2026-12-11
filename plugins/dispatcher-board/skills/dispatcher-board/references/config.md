# Host config

File: `.claude/dispatcher-board.json` at the host repository root. Scripts look for the `DISPATCHER_CONFIG` environment variable first, then `./.claude/dispatcher-board.json`.

The loader refuses unknown keys and any key that starts with `allow`. A config can add never-list lines (`extraNever`) but cannot remove or soften one from SKILL.md. Board settings (`MAX_SESSIONS`, `POLL_MINUTES`, `STOP`, `AUTO_*`, `VETO_HOURS`, `MAX_PR_LINES`, `MAX_FIX_ROUNDS`, `PRIORITY`) are never config keys; they come from the board.

## Keys

| Key | Type | Default | Meaning |
|---|---|---|---|
| `repo` | string | required | Host repository, `owner/name`. |
| `board` | integer | required | Board issue number. |
| `ownerLogin` | string | required | Login whose comments are instructions. |
| `ownerName` | string | `ownerLogin` | Name used when writing to the owner. |
| `dispatcherPrefix` | string | `[dispatcher]` | Starts every comment the dispatcher writes. |
| `footer` | string | `""` | Text an agent adds to its comments; a comment containing it is never an instruction. |
| `botPrefix` | string | `""` | Prefix of comments a bot posts under the owner login. Empty means no bot. |
| `botAllowed` | string[] | `[]` | The only instruction lines a `botPrefix` comment may use. |
| `labels.owner` | string | `owner` | Item needs the owner. |
| `labels.held` | string | `held` | Item waits for a date or dependency. |
| `labels.parked` | string | `parked` | Item is set aside on purpose. |
| `labels.task` | string | `task` | Item a child may take. |
| `labels.epic` | string | `epic` | Parent item, never taken by a child. |
| `neverPick` | integer[] | `[]` | Issues the dispatcher never starts. |
| `notBefore` | object | `{}` | Issue number to ISO date; no start before it. |
| `trackers` | integer[] | `[]` | Long-lived issues that are not tasks. |
| `ideas` | integer[] | `[]` | Issues that are ideas, not work. |
| `extraNever` | string[] | `[]` | Extra never-list lines. Printed at the top of each poll turn. |
| `models` | object | `{}` | Model per role: `child`, `validator`, `poll`. |
| `childPrompt` | string | `""` | Path to the first prompt for children. Empty uses `templates/child-prompt.md`. |
| `validator.extraChecks` | string[] | `[]` | Extra checks the validator runs on the head. |
| `limits` | object | `{}` | Host limits the dispatcher reports and never raises. |
| `acceptedRed` | (string \| {name, conclusion})[] | `[]` | Red checks counted as ok. A bare name accepts that check whenever it is red, so prefer `{name, conclusion}`. Live reds count only conditionally: the Codex gate only when cancelled, and code scanning only while still running after 300 s. |
| `deploy.workflowId` | integer | none | Deploy workflow whose run proves a merge shipped. |
| `deploy.skipBuildSeconds` | integer | `240` | If no deploy run exists after this many seconds, the build was skipped: wait for main CI only. |
| `deploy.quietSeconds` | integer | `300` | Wait at most this long for PR CI to drain before each merge. |
| `productionCheck` | string | `""` | Command that must show production serving the merged sha. |
| `reply.handoffTemplate` | string | `""` | Path to the handoff template. Empty uses `templates/handoff-comment.md`. |
| `reply.lint` | string[] | `[]` | Commands that must pass on the handoff text. |
| `picker.command` | string | `""` | Command run on `FILL`; prints `PICK slot <n>: #<issue>` or `EMPTY slot <n>: <reason>`. |
| `rulesDoc` | string | `""` | Path to the host's own rules, given to children. |

## Example

```json
{
  "repo": "example/app",
  "board": 7,
  "ownerLogin": "alice",
  "ownerName": "Alice",
  "dispatcherPrefix": "[dispatcher]",
  "footer": "Posted by an agent",
  "botPrefix": "[helper]",
  "botAllowed": ["STOP: yes", "STOP: no"],
  "labels": {"owner": "owner", "held": "held", "parked": "parked", "task": "task", "epic": "epic"},
  "neverPick": [3],
  "notBefore": {"21": "2027-01-15"},
  "trackers": [4],
  "ideas": [5],
  "extraNever": ["Never touch files under infra/ without the owner."],
  "models": {"child": "sonnet", "validator": "opus", "poll": "haiku"},
  "childPrompt": "docs/child-prompt.md",
  "validator": {"extraChecks": ["npm run lint"]},
  "limits": {"bundleKb": 300},
  "acceptedRed": [{"name": "code-scanning", "conclusion": "cancelled"}],
  "deploy": {"workflowId": 123, "skipBuildSeconds": 240, "quietSeconds": 300},
  "productionCheck": "scripts/check-prod.sh",
  "reply": {"handoffTemplate": "docs/handoff.md", "lint": ["scripts/lint-reply.sh"]},
  "picker": {"command": "scripts/pick.sh"},
  "rulesDoc": "docs/rules.md"
}
```
