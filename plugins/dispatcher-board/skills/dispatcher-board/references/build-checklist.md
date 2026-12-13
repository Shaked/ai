# Build checklist

A plan and pull request that build a tool, server, bot or command answer each line, or say why it does not apply.

- Metrics: count, latency and error reason per tool or command, and tokens and cost per model call (metrics-emit skill);
  where they are stored; the command, page or tool the owner reads them with.
- Flags: Shaked/ai#58 (feature-flags skill).
- Menus: every command is reachable from a button; a command missing its input asks for it; subcommands follow one pattern.
- Surfaces: the same capability on UI, API and MCP, or the reason one is missing.
