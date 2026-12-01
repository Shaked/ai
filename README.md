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

[Templated Responses](plugins/templated-responses/skills/templated-responses/SKILL.md) leads with a TLDR and numbered next steps. It includes human blockers and runnable instructions when they apply.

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

Sign in to Codex and Claude Code, then run `pre-commit install` with [pre-commit](https://pre-commit.com/#installation) installed. The hook runs for staged plugin, marketplace, or eval changes. Run `python3 evals/run.py` anytime and see `results.json` for the results.

If you installed the original Git hook, run `git config --local --unset core.hooksPath` before installing pre-commit.
