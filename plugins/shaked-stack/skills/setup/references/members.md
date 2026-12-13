# Members

Read `<skill dir>/../../stack.json`. List each member as installed, missing or optional (installed: [check.md](check.md)).
Print the install lines for this runtime; install nothing yourself.
Claude Code `claude plugin marketplace add Shaked/ai`, then `claude plugin install <name>@shaked-plugins`; Codex `codex plugin marketplace add Shaked/ai`, then `codex plugin add <name>@shaked-plugins`.
A member with an `install` field uses that line on Claude Code; on Codex print its `source` and ask.

Another marketplace without an `install` field: print its `source` and ask the owner for the marketplace name; never guess it.
