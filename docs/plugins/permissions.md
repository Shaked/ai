# Permissions

[Permissions](../../plugins/permissions/skills/permissions/SKILL.md) lets read-only shell commands run without a prompt. A `PreToolUse` hook only allows or falls through, never denies, and does nothing until `setup` writes `.claude/permissions.json` after the owner says yes. Database access is never allowed: the stack rule says Claude does not connect to a database; a script in CI/CD or a job does.

**Claude Code**

```sh
claude plugin marketplace add Shaked/ai
claude plugin install permissions@shaked-plugins
```

**Codex** has no hook; the skill prints prefix rules for the owner to add by hand.
