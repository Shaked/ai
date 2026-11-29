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

## Local evals

Sign in to Codex and Claude Code, then run `pre-commit install` with [pre-commit](https://pre-commit.com/#installation) installed. The hook runs for staged plugin, marketplace, or eval changes. Run `python3 evals/run.py` anytime and see `results.json` for the results.

Run one suite with Codex when Claude Code is unavailable.

```sh
python3 evals/run.py --runtime codex --suite templated-responses/skills/templated-responses
```

Use `--runtime claude` to generate and grade answers with Claude Code alone.

If you installed the original Git hook, run `git config --local --unset core.hooksPath` before installing pre-commit.
