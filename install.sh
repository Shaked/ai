#!/bin/sh
# Installs every plugin of this marketplace but the dispatcher, for each of Claude Code, Codex and Grok Build on this machine.
# The list comes from the marketplace itself, so a plugin that reaches main is installed by the next run. Safe to run again: it then updates.
set -u
SOURCE=Shaked/ai
MARKET=shaked-plugins
SKIP=dispatcher-board
# The plugin names of this marketplace in a tool's JSON list, one a line.
names() { "$@" 2>/dev/null | grep -o "\"[a-z0-9-]*@$MARKET\"" | tr -d '"' | sed "s/@$MARKET\$//" | sort -u | grep -vx "$SKIP"; }
# A tool that already has shaked-stack from another marketplace is managed there: installing here too would give it every plugin twice.
elsewhere() { "$@" 2>/dev/null | grep -o '"shaked-stack@[^"]*"' | grep -qv -e "@$MARKET\"" -e '@synced"'; }
if ! command -v claude >/dev/null 2>&1; then :
elif elsewhere claude plugin list --json; then
  echo "shaked-stack: Claude Code has it from another marketplace; left as it is" >&2
else
  claude plugin marketplace add "$SOURCE" >/dev/null 2>&1
  claude plugin marketplace update "$MARKET" >/dev/null 2>&1
  for plugin in $(names claude plugin list --available --json); do
    claude plugin install --scope user "$plugin@$MARKET" >/dev/null 2>&1
    claude plugin update --scope user "$plugin@$MARKET" >/dev/null 2>&1
  done
  claude plugin list --json 2>/dev/null | grep -q "shaked-stack@$MARKET" || echo "shaked-stack: Claude Code did not install it" >&2
fi
if ! command -v codex >/dev/null 2>&1; then :
elif elsewhere codex plugin list --json; then
  echo "shaked-stack: Codex has it from another marketplace; left as it is" >&2
else
  codex plugin marketplace add "$SOURCE" >/dev/null 2>&1
  codex plugin marketplace upgrade "$MARKET" >/dev/null 2>&1
  for plugin in $(names codex plugin list --available --json); do
    codex plugin add "$plugin@$MARKET" >/dev/null 2>&1 || echo "shaked-stack: Codex did not install $plugin" >&2
  done
fi
if command -v grok >/dev/null 2>&1; then
  grok plugin marketplace add "$SOURCE" >/dev/null 2>&1
  grok plugin marketplace update >/dev/null 2>&1
  listed=$(curl -fsSL "https://raw.githubusercontent.com/$SOURCE/main/.claude-plugin/marketplace.json" 2>/dev/null \
    | grep -o '"name": *"[a-z0-9-]*"' | sed 's/.*"\([a-z0-9-]*\)"$/\1/' | grep -vx -e "$MARKET" -e "$SKIP")
  for plugin in ${listed:-shaked-stack}; do
    grok plugin install "$plugin" --trust >/dev/null 2>&1 || echo "shaked-stack: Grok Build did not install $plugin" >&2
  done
fi
exit 0
