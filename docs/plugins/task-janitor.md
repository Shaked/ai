# Task Janitor

[Task Janitor](../../plugins/task-janitor/skills/task-janitor/SKILL.md) finds done-but-open, duplicate, stale, mis-ordered and stuck work with read-only Node 20 scripts that have no model inside and never write to GitHub. Pass 1 reads the issues; pass 2 matches Claude Code sessions with issues; `/janitor` runs both and posts a summary, and `/status` prints a status board. The skill applies only the safe fixes it lists. Host values (the repository, the owner's name, the report, board, dispatcher and manual-tests issues, an optional reply lint) come from `.claude/task-janitor.json` and `.claude/stack.json`. Pass 2 and the board need the Claude Code session tools; on Codex only pass 1 runs.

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
