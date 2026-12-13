# Members

Read `<skill dir>/../../stack.json`. List members as installed, missing or optional; installed means in the runtime's plugin list (Claude Code `claude plugin list`; Codex: ask the owner).
Print install lines, install nothing: `claude plugin install <name>@shaked-plugins` or `codex plugin add <name>@shaked-plugins`, after `claude plugin marketplace add Shaked/ai` or `codex plugin marketplace add Shaked/ai`.
An `install` field is that line on Claude Code; on Codex print its `source` and ask. With none, print `source` and ask the owner for the marketplace name; do not guess it.

`requires`: outside plugins and skills, installed by the dependency tool, never copied. Point to a skill as "Read <set>'s `<name>` SKILL.md and follow it." (the Skill tool refuses most).
