# Members

Read `<skill dir>/../../stack.json`. List members as installed ([check.md](check.md)), missing or optional.
Print runtime commands. Install nothing.
Claude Code `claude plugin marketplace add Shaked/ai`, then `claude plugin install <name>@shaked-plugins`; Codex `codex plugin marketplace add Shaked/ai`, then `codex plugin add <name>@shaked-plugins`.
For custom installs use `install` on Claude, on Codex print its `source` and ask.
Without `install`, show outside `source` and ask for the marketplace name.

Prefer host cleanup. `ai-cleanup` schedules nothing.

`requires` lists external dependencies. Never copy them. Read <set>'s `<name>` SKILL.md and follow it. Most disable model invocation.
