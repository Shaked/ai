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

## Local evals

Sign in to Codex and Claude Code, then run `pre-commit install` with [pre-commit](https://pre-commit.com/#installation) installed. The hook runs for staged plugin, marketplace, or eval changes. Run `python3 evals/run.py` anytime and see `results.json` for the results.

If a command calls a skill in the same plugin, put a Markdown link to `../skills/<name>/SKILL.md` on its own line in the command body. The runner includes that skill in the command's eval.

If you installed the original Git hook, run `git config --local --unset core.hooksPath` before installing pre-commit.

## Janitor

[Janitor](plugins/janitor/skills/) finds likely duplicate issues and turns GitHub work into an evidence-linked HTML report. It only reads GitHub.

**Codex**

```sh
codex plugin marketplace add .
codex plugin add janitor@shaked-plugins
```

Type `$` and select `janitor:duplicate-issues` or `janitor:work-reconciliation`. Codex saves the work report as a local HTML file.

**Claude Code**

```sh
claude plugin marketplace add .
claude plugin install janitor@shaked-plugins
```

Run `/janitor:find-duplicate-issues [scope]` to find duplicates or `/janitor:restate-work [scope]` to restate work. Leave off the scope to use the current repository.

For duplicate issues, give a repository, label, or list of issues. For the work report, give repositories or links to issues and pull requests. Claude Code creates a private Artifact when available and saves local HTML otherwise.
