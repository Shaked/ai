# Permissions

Only on yes, in this turn, to the exact rules shown. Print the member's install line ([members.md](members.md)); install nothing.
After setup, a host repository's own policy file and `.claude/permissions.json` change only through the owner's own pull request.

1. Ask which check and lint commands to name, and which query tool is bound to a read-only role (none is fine).
2. Show `.claude/permissions.json` ([permissions skill](../../../../permissions/skills/permissions/SKILL.md)) and the role tool's `permissions.allow` entry.
3. On yes write them, keeping other `.claude/settings.json` keys. On Codex print the `rules codex` output and the owner's manual step: add the lines to `~/.codex/rules/default.rules`.
4. Owner's manual step: create the read-only role (`SELECT` only, statement timeout). Never create it or read its secret.
