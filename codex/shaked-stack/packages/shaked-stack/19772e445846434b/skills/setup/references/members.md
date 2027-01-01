# Members

Read `<skill dir>/../../stack.json`. List members as installed ([check.md](check.md)), missing or optional.
Print the install lines for this runtime; install nothing yourself.
Claude Code `claude plugin marketplace add Shaked/ai`, then `claude plugin install <name>@shaked-plugins`; Codex `codex plugin marketplace add Shaked/ai`, then `codex plugin add <name>@shaked-plugins`.
A member's `install` field: use that line on Claude Code; on Codex print its `source` and ask.

Another marketplace without one: print its `source`, ask the owner for its name; never guess.

`requires`: outside plugins and skills, installed by the dependency tool, never copied. Point to a skill as "Read <set>'s `<name>` SKILL.md and follow it." (the Skill tool refuses most).
