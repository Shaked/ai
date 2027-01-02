# AI Cleanup

[AI Cleanup](../../plugins/ai-cleanup/skills/ai-cleanup/SKILL.md) removes the clutter coding agents leave in a repository: dead code, needless comments, duplicated helpers, finished plans, and docs that no longer match the code. Each change needs proof. Reviews report findings only. An authorized run can open one small pull request for a person to merge.

For a scoped request, try “Clean up the README and the preview tests.” You can also name `shaked-stack:ai-cleanup` once. The standalone name is `ai-cleanup:ai-cleanup`.

- [clean-docs](../../plugins/shaked-stack/skills/clean-docs/SKILL.md) combines pstack’s technical-writing and unslop with Humanizer.
  It removes empty slogans and filler while preserving commands, warnings and literal examples.
- [useful-tests](../../plugins/layers/skills/useful-tests/SKILL.md) applies pstack’s testing principle. It checks which bugs each assertion catches and which harmless changes should pass.
- A request covering both uses both skills and stops there. A review leaves files untouched.

For repository cleanup, follow the host’s workflow. Use pstack to simplify and verify changes.
Report missing dependencies and defer unverified removals. Standalone installs need the same skills for those tasks.
Enabling cleanup creates no schedule.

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
