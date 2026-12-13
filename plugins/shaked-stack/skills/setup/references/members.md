# Members

Read `<skill dir>/../../stack.json`. List each member as installed, missing or optional; installed means it is in the runtime's installed plugin list (Claude Code `claude plugin list`; Codex: ask the owner).
Print the install lines for the runtime in use and install nothing yourself.
Claude Code `claude plugin install <name>@shaked-plugins`, Codex `codex plugin add <name>@shaked-plugins`.
A member with an `install` field uses that line on Claude Code; on Codex print its `source` and ask.

Other marketplaces: `stack.json` names the marketplace in `source`. For a member outside this repository, print its `install` field. With none, print the `source` and ask the owner for the marketplace name; do not guess it. Add this marketplace first: `claude plugin marketplace add Shaked/ai` or `codex plugin marketplace add Shaked/ai`.
