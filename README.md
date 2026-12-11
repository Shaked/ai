# Skills

## Code for Capabilities

[Code for Capabilities](plugins/code-for-capabilities/skills/code-for-capabilities/SKILL.md)

**Claude Code**

```sh
claude plugin marketplace add Shaked/skills
claude plugin install code-for-capabilities@shaked-plugins
```

Run `/code-for-capabilities:review-capabilities` to review a diff.

**Codex**

```sh
codex plugin marketplace add Shaked/skills
codex plugin add code-for-capabilities@shaked-plugins
```

Select the skill with `$code-for-capabilities` when asking Codex to review a diff.

## Templated Responses

[Templated Responses](plugins/templated-responses/skills/templated-responses/SKILL.md) gives handoffs a short summary and numbered next steps. Ask for a work report to record verification, human actions, and next steps. Ask for an issue draft to get a clear problem statement and acceptance checks.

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

[Dispatcher Board](plugins/dispatcher-board/skills/dispatcher-board/SKILL.md) runs a dispatcher session from one GitHub board issue. Only comments by the owner's login set `MAX_SESSIONS`, `POLL_MINUTES`, `STOP` and the priority list. A bot that posts under that login counts as the owner. The poll is one API call and a filter, so a quiet board costs one line.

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

## Local evals

Install the eval dependency with Node.js 22.22 or later. Sign in to Codex and Claude Code to run the full suite.

```sh
npm ci --prefix evals
python3 evals/run.py
```

Run `pre-commit install` to run live evals on staged plugin, marketplace, or eval changes. `python3 evals/run.py --check` validates the marketplaces and fixtures offline.

Run one suite with Codex when Claude Code is unavailable.

```sh
python3 evals/run.py --runtime codex --suite templated-responses/skills/templated-responses
```

Use `--runtime claude` to generate and grade answers with Claude Code alone.

Promptfoo runs the templated-responses cases through the signed-in CLI and checks the Markdown format. Python grades its answers against the blinded rubric. The run requires each with-skill answer to pass both checks. See `results.json` for the grades. To open the local format results, run `./evals/node_modules/.bin/promptfoo view evals/.promptfoo`.

If you installed the original Git hook, run `git config --local --unset core.hooksPath` before installing pre-commit.
