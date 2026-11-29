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

## Workflows

[Four Stage](plugins/workflows/skills/four-stage/SKILL.md) sets a reviewed plan, one writer, and plan-bound validation.

From this checkout, add the local marketplace and install the plugin.

**Claude Code**

```sh
claude plugin marketplace add .
claude plugin install workflows@shaked-plugins
```

Run `/workflows:four-stage` to invoke the skill, or `/workflows:run-four-stage` to use its thin command wrapper.

**Codex**

```sh
codex plugin marketplace add .
codex plugin add workflows@shaked-plugins
```

Select `$four-stage` when asking Codex to carry out a planned change.

## Review

[Consensus](plugins/review/skills/consensus/SKILL.md) gathers two independent read-only reviews of one fixed revision and reconciles their findings.

From this checkout, add the local marketplace and install the plugin.

**Claude Code**

```sh
claude plugin marketplace add .
claude plugin install review@shaked-plugins
```

Run `/review:consensus` to invoke the skill, or `/review:run-consensus` to use its thin command wrapper.

**Codex**

```sh
codex plugin marketplace add .
codex plugin add review@shaked-plugins
```

Select `$consensus` when asking Codex to review the current changes.

## Local evals

Sign in to Codex and Claude Code, then run `pre-commit install` with [pre-commit](https://pre-commit.com/#installation) installed. The hook runs for staged plugin, marketplace, or eval changes. Run `python3 evals/run.py` anytime and see `results.json` for the results.

If you installed the original Git hook, run `git config --local --unset core.hooksPath` before installing pre-commit.
