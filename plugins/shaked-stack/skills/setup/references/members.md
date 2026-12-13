# Members

Read `<skill dir>/../../stack.json`. List each member as installed, missing or optional; installed means it is in the runtime's installed plugin list (Claude Code `claude plugin list`; Codex: ask the owner).
Print the install lines for the runtime in use and install nothing yourself.
Claude Code `claude plugin install <name>@shaked-plugins`, Codex `codex plugin add <name>@shaked-plugins`.
A member with an `install` field uses that line on Claude Code; on Codex print its `source` and ask.

Other marketplaces: a member outside this repository prints its `install` field; with none, print its `source` and ask the owner for the marketplace name, never guess it. Add that marketplace first: `claude plugin marketplace add <source>` or `codex plugin marketplace add <source>`.
