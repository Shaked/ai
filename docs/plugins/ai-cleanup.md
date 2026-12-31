# AI Cleanup

[AI Cleanup](../../plugins/ai-cleanup/skills/ai-cleanup/SKILL.md) removes the clutter coding agents leave in a repository: dead code, needless comments, duplicated helpers, finished plans, and docs that no longer match the code. Each run needs proof per item and ends in one small pull request that a person merges. Run it by hand, or once a week from a scheduled task.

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
