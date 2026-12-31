# Dispatcher Board

[Dispatcher Board](../../plugins/dispatcher-board/skills/dispatcher-board/SKILL.md) runs a dispatcher session from one GitHub board issue. It keeps up to `MAX_SESSIONS` child sessions busy, has a stronger model review the exact head of every pull request, merges by merge commit at that head, checks production, posts the handoff and closes the issue.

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
