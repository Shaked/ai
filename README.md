# Skills

## Code for Capabilities

[Code for Capabilities](plugins/code-for-capabilities/skills/code-for-capabilities/SKILL.md)

**Claude Code**

```sh
claude plugin marketplace add Shaked/ai
claude plugin install code-for-capabilities@shaked-plugins
```

Run `/code-for-capabilities:review-capabilities` to review a diff.

**Codex**

```sh
codex plugin marketplace add Shaked/ai
codex plugin add code-for-capabilities@shaked-plugins
```

Select the skill with `$code-for-capabilities` when asking Codex to review a diff.

## Templated Responses

[Templated Responses](plugins/templated-responses/skills/templated-responses/SKILL.md) makes owner replies plain: the answer first in prose, a `What you need to do` section with numbered steps only when the owner has a step, and details behind one link. A reply with no step says nothing about it: the line `Nothing needed from you.` fails the lint on every surface. `scripts/reply_lint.py` checks it. In chat it blocks only a few near-certain mistakes, because a blocked reply is shown twice: that retired line, `<details>` or `<summary>` tags (chat shows them as text), the heading without numbered steps, internal ids, a checks claim without its link, and a status answer over 60 words. GitHub comments and Telegram messages also keep a shape: the heading first with linked steps, at most three lines of what happened, 120 words, items named in words, no question except a lone one, and details in a GitHub `<details>` block or a Telegram `<blockquote expandable>`. On Claude Code an end-of-turn hook runs the lint by default, and also on Telegram MCP text (`notify.py` keeps its own templates) and on GitHub comments posted with `gh api` or an MCP tool that open with the heading or mention the owner (`gh issue comment` and `gh pr comment` are not checked, and neither is a comment with no step and no mention, such as a dispatcher handoff: lint those with the script); set `reply.hook` to false in `.claude/stack.json` to turn it off. The Stop hook also fires in machine-facing child sessions, where a last line `PUSHED <sha> PR <n>` or `BLOCKED <reason>` skips the check; a reply the owner asked for as JSON, CSV or TSV passes when it is only that format. Codex has no hook, so the skill makes the lint a required step. Owner questions go through the question tool, one at a time, with previews for visible or numeric choices.

From this checkout, add the local marketplace and install the plugin.

**Codex**

```sh
codex plugin marketplace add .
codex plugin add templated-responses@shaked-plugins
```

Example prompt: `$templated-responses Summarize this fix and show me how to verify it.`

**Claude Code**

```sh
claude plugin marketplace add .
claude plugin install templated-responses@shaked-plugins
```

Run `/templated-responses:templated-responses` with your request.

## Dispatcher Board

[Dispatcher Board](plugins/dispatcher-board/skills/dispatcher-board/SKILL.md) runs a dispatcher session from one GitHub board issue. It keeps up to `MAX_SESSIONS` child sessions busy, has a stronger model review the exact head of every pull request, merges by merge commit at that head, checks production, posts the handoff and closes the issue.

Only the owner's comments are instructions, and a quiet board costs one poll line. A host repository adds its settings in `.claude/dispatcher-board.json` (see `references/config.md`).

It is off by default. A repository turns it on with `dispatcher-board` in `members` of `.claude/stack.json` and `"dispatcher-board@shaked-plugins": true` in `.claude/settings.json`.

**Claude Code**

```sh
claude plugin marketplace add Shaked/ai
claude plugin install dispatcher-board@shaked-plugins
```

**Codex**

```sh
codex plugin marketplace add Shaked/ai
codex plugin add dispatcher-board@shaked-plugins
```

## Shaked Stack

[Shaked Stack](plugins/shaked-stack/skills/setup/SKILL.md) is a bundle with a `setup` skill. It lists the member plugins, writes the stack and board configs, labels, the role-to-model rule, `.claude/settings.json` and, for a deployed app, the observability page in the host repository, and does nothing until the owner asks. `setup audit` reports the owner's repeats, blocked children and pointless prompts, read-only. Required members: `templated-responses`, `observability` and `artifact-style`.

**Claude Code**

```sh
claude plugin marketplace add Shaked/ai
claude plugin install shaked-stack@shaked-plugins
```

**Codex**

```sh
codex plugin marketplace add Shaked/ai
codex plugin add shaked-stack@shaked-plugins
```

### GitHub notifications

What the stack causes, and what setup avoids:

- **Pull requests under the owner's account.** Child sessions open PRs with `gh api -X POST repos/<repo>/pulls`, and the owner is the author. GitHub notifies an author of each review and comment on their own PR.
- **Codex review bot.** When automatic Codex review is on, the bot posts a review summary on every pull request, so each one notifies the owner. This is the likely cause of the unexpected updates (not confirmed; the owner can check the footer of one notification email). Open for the owner: turn off automatic Codex review for these repositories, or keep it and mute.
- **Example workflows.** `notify-labels.yml` and `notify-dispatch.yml` call the reusable `owner-updates-needs-you.yml` and `owner-updates-send.yml` in Shaked/ai, pinned by tag. `notify-labels.yml` runs when the owner adds the needs-you label, holds no secret, and starts `notify-dispatch.yml` on the default branch. `notify-dispatch.yml` sends, and can read the two Telegram values from a 1Password vault. Whether GitHub notifies the account that started a failed run is not checked here.
- **Setup** writes no assignee, review request or @mention for the owner. It does not subscribe anyone; GitHub's author rule above still applies.
- Task issues that sessions open under the owner's account also subscribe the owner as author. Setup cannot change that.

## Owner Updates

[Owner updates](plugins/owner-updates/skills/owner-updates/SKILL.md) sends the owner one short Telegram message of seven kinds: deploy, preview, needs-you, handoff, incident, alert and status. `message.py` builds it once and `channels/telegram.py` sends it; `notify.py` checks quiet hours, rate and dedupe, and reads the token only from the variable named in `.claude/stack.json`. Set `NOTIFY_DRY_RUN=1` to see the text without sending. `needs_you.py` decides when an issue or PR needs the owner, and two example GitHub workflows (label and dispatch) send from Actions with read-only permissions.

**Claude Code**

```sh
claude plugin marketplace add Shaked/ai
claude plugin install owner-updates@shaked-plugins
```

**Codex**

```sh
codex plugin marketplace add Shaked/ai
codex plugin add owner-updates@shaked-plugins
```

## Feature Flags

[Feature Flags](plugins/feature-flags/skills/feature-flags/SKILL.md) puts new behaviour behind a named flag with two or more values, set by audience (`none`, `admin`, `all`) or chosen by each user. It holds the resolution order, when to add and remove a flag, a conformance fixture every project runs in its own tests, and a reference schema and resolver in SQL and pseudo-code.

**Claude Code**

```sh
claude plugin marketplace add Shaked/ai
claude plugin install feature-flags@shaked-plugins
```

**Codex**

```sh
codex plugin marketplace add Shaked/ai
codex plugin add feature-flags@shaked-plugins
```

## Permissions

[Permissions](plugins/permissions/skills/permissions/SKILL.md) lets read-only shell commands run without a prompt. A `PreToolUse` hook only allows or falls through, never denies, and does nothing until `setup` writes `.claude/permissions.json` after the owner says yes. Database access is never allowed: the stack rule says Claude does not connect to a database; a script in CI/CD or a job does.

**Claude Code**

```sh
claude plugin marketplace add Shaked/ai
claude plugin install permissions@shaked-plugins
```

**Codex** has no hook; the skill prints prefix rules for the owner to add by hand.

## Task Janitor

[Task Janitor](plugins/task-janitor/skills/task-janitor/SKILL.md) finds done-but-open, duplicate, stale, mis-ordered and stuck work with read-only Node 20 scripts that have no model inside and never write to GitHub. Pass 1 reads the issues; pass 2 matches Claude Code sessions with issues; `/janitor` runs both and posts a summary, and `/status` prints a status board. The skill applies only the safe fixes it lists. Host values (the repository, the owner's name, the report, board, dispatcher and manual-tests issues, an optional reply lint) come from `.claude/task-janitor.json` and `.claude/stack.json`. Pass 2 and the board need the Claude Code session tools; on Codex only pass 1 runs.

**Claude Code**

```sh
claude plugin marketplace add Shaked/ai
claude plugin install task-janitor@shaked-plugins
```

**Codex**

```sh
codex plugin marketplace add Shaked/ai
codex plugin add task-janitor@shaked-plugins
```

## Metrics

[Metrics emit](plugins/metrics/skills/metrics-emit/SKILL.md) joins a repository with a central metrics service (one line on its source list) and holds the event shape, its caps and the dry run. [Metrics read and act](plugins/metrics/skills/metrics-read-act/SKILL.md) reads the service's summary, decides what is a problem, names one cause, opens an issue from a template with the numbers and never changes a limit. The app name, repository and service addresses come from `.claude/metrics.json` (they were the `metrics` section of `.claude/agent-kit.json` before the plugin moved into this repository; move them), read by `scripts/metrics-config.py`; `scripts/finding-check.py` checks the issue body.

**Claude Code**

```sh
claude plugin marketplace add Shaked/ai
claude plugin install metrics@shaked-plugins
```

**Codex**

```sh
codex plugin marketplace add Shaked/ai
codex plugin add metrics@shaked-plugins
```

## PR Workflow

[PR Workflow](plugins/pr-workflow/skills/pr-workflow/SKILL.md) is the order of work for an agent that changes a GitHub repository, from scope and branch to checks; its helper `agent-pr.sh` and its settings are in that file.

**Claude Code**

```sh
claude plugin marketplace add Shaked/ai
claude plugin install pr-workflow@shaked-plugins
```

**Codex**

```sh
codex plugin marketplace add Shaked/ai
codex plugin add pr-workflow@shaked-plugins
```

## Contract Tests

[Contract Tests](plugins/contract-tests/skills/contract-tests/SKILL.md) is a method for end-to-end contract tests of a server and the clients that talk to it, run with no person, no client binary, no browser sign-in and no paid model call. It keeps the server real, mocks each human or binary step with a protocol speaker, follows discovery, uses one profile per client, fails on hidden spend and proves each write atomic and idempotent. It ships text only, no scripts. Helper names and paths come from the host's own short skill, which links to this one. It reads the same on Claude Code and on Codex.

[Closed Loop](plugins/contract-tests/skills/closed-loop/SKILL.md), in the same plugin, says when a feature is done: one check goes the way its user goes and compares what the user reads with what the system answered. Stand-ins run on every pull request, and one run with the real outside service runs on the main branch, after merges, on a schedule and by hand.

**Claude Code**

```sh
claude plugin marketplace add Shaked/ai
claude plugin install contract-tests@shaked-plugins
```

**Codex**

```sh
codex plugin marketplace add Shaked/ai
codex plugin add contract-tests@shaked-plugins
```

## Layers

[Layers](plugins/layers/skills/layers/SKILL.md) builds a feature in layers. Layer 0 runs the whole path with a fake in place of every outside part, and holds it to case files: `<name>.in` is an input and `<name>.out` is the output the plan expects. Each later layer makes one part real and runs the same cases. A wrong assumption changes the plan and goes back to layer 0.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/layers/layers-dark.gif">
  <img src="docs/layers/layers-light.gif" width="920" alt="Animation: layer 0 fills step by step as one lane of fakes. Each later layer starts beside it with one more real part and is compared with the lane on its left. Three workflows grow side by side, and at the end every lane matches.">
</picture>

[Side by Side](plugins/layers/skills/side-by-side/SKILL.md), in the same plugin, runs two or more implementations of one part through the same cases, for example SQLite, Postgres and DynamoDB, and prints one table of the differences. [Coding in layers](docs/layers/README.md) explains the method, and the animation above is a recording of [the interactive page](docs/layers/index.html).

**Claude Code**

```sh
claude plugin marketplace add Shaked/ai
claude plugin install layers@shaked-plugins
```

**Codex**

```sh
codex plugin marketplace add Shaked/ai
codex plugin add layers@shaked-plugins
```

## Artifact Style

[Artifact Style](plugins/artifact-style/skills/artifact-style/SKILL.md) gives every artifact and standalone HTML page one look: white paper, violet actions, system type and a dark theme. The skill has a [tokens file](plugins/artifact-style/skills/artifact-style/references/tokens.css) to copy into the page, and the widths and themes to check before a page is published. A host repository with its own `DESIGN.md` keeps that file for pages that show its product.

**Claude Code**

```sh
claude plugin marketplace add Shaked/ai
claude plugin install artifact-style@shaked-plugins
```

**Codex**

```sh
codex plugin marketplace add Shaked/ai
codex plugin add artifact-style@shaked-plugins
```

## AI Cleanup

[AI Cleanup](plugins/ai-cleanup/skills/ai-cleanup/SKILL.md) removes the clutter coding agents leave in a repository: dead code, needless comments, duplicated helpers, finished plans, and docs that no longer match the code. Each run needs proof per item and ends in one small pull request that a person merges. Run it by hand, or once a week from a scheduled task.

**Claude Code**

```sh
claude plugin marketplace add Shaked/ai
claude plugin install ai-cleanup@shaked-plugins
```

**Codex**

```sh
codex plugin marketplace add Shaked/ai
codex plugin add ai-cleanup@shaked-plugins
```

## Local evals

Sign in to Codex and Claude Code, then run `pre-commit install` with [pre-commit](https://pre-commit.com/#installation) installed. The hook runs for staged plugin, marketplace, or eval changes. Run `python3 evals/run.py` anytime and see `results.json` for the results.

If you installed the original Git hook, run `git config --local --unset core.hooksPath` before installing pre-commit.

## Tailnet Publish

[Tailnet Publish](plugins/tailnet-publish/skills/tailnet-publish/SKILL.md) puts an HTML or Markdown document on your private tailnet at `/docs/<slug>`. It adds one Tailscale Serve route per document, checks the content over HTTPS and keeps every other route. It never turns on Funnel. It needs Python 3, curl, Caddy and Tailscale, and Node.js for Markdown.

**Claude Code**

```sh
claude plugin marketplace add Shaked/ai
claude plugin install tailnet-publish@shaked-plugins
```

**Codex**

```sh
codex plugin marketplace add Shaked/ai
codex plugin add tailnet-publish@shaked-plugins
```

## Phone sign-in over Tailscale

[Phone sign-in](plugins/tailnet-callback/skills/tailnet-callback/SKILL.md) helps when a phone opens a sign-in meant for a computer.
Start in the desktop browser when the provider supports phone approval. Approve on the phone and leave the browser open on the computer.
The return goes straight to the waiting app. There is no address to edit.

For a loopback redirect, the optional helper accepts one connection from a single online phone on the same Tailscale account.
It requires Python 3.10+, `tailscale`, `lsof`, `ps` and a waiting Codex CLI on macOS or Linux.
It stops after one connection, a listener or device change, cancellation, or ten minutes.
This fallback requires editing the final host on the phone. Keep the full return URL private.

| Client | Install from the configured marketplace | Invoke |
| --- | --- | --- |
| Claude Code | `claude plugin install tailnet-callback@shaked-plugins` | `/tailnet-callback:tailnet-callback` |
| Codex | `codex plugin add tailnet-callback@shaked-plugins` | `$tailnet-callback` |

## Observability

[Observability](plugins/observability/skills/observability/SKILL.md) makes an agent look at what a live app recorded before it explains a problem and after each deploy: errors, logs and usage numbers. It also sets that up in a project and checks it. It needs no tool of its own and names no vendor.

**Claude Code**

```sh
claude plugin marketplace add Shaked/ai
claude plugin install observability@shaked-plugins
```

**Codex**

```sh
codex plugin marketplace add Shaked/ai
codex plugin add observability@shaked-plugins
```
