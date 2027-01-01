#!/bin/sh
# Installs shaked-stack, and everything it needs, for each of Claude Code, Codex and Grok Build that is on this machine.
# Safe to run again: it then updates them.
set -u
SOURCE=Shaked/ai
MARKET=shaked-plugins
OTHERS="code-for-capabilities templated-responses owner-updates feature-flags permissions task-janitor metrics pr-workflow contract-tests layers artifact-style ai-cleanup tailnet-publish tailnet-callback observability pstack mattpocock-skills humanizer"
# A tool that already has shaked-stack from another marketplace is managed there: installing here too would give it every plugin twice.
elsewhere() { "$@" 2>/dev/null | grep -o '"shaked-stack@[^"]*"' | grep -qv -e "@$MARKET\"" -e '@synced"'; }
if ! command -v claude >/dev/null 2>&1; then :
elif elsewhere claude plugin list --json; then
  echo "shaked-stack: Claude Code has it from another marketplace; left as it is" >&2
else
  claude plugin marketplace add "$SOURCE" >/dev/null 2>&1
  claude plugin marketplace update "$MARKET" >/dev/null 2>&1
  claude plugin install --scope user "shaked-stack@$MARKET" >/dev/null 2>&1
  for plugin in shaked-stack $OTHERS; do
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
  for plugin in shaked-stack $OTHERS; do
    codex plugin add "$plugin@$MARKET" >/dev/null 2>&1 || echo "shaked-stack: Codex did not install $plugin" >&2
  done
fi
if command -v grok >/dev/null 2>&1; then
  grok plugin marketplace add "$SOURCE" >/dev/null 2>&1
  grok plugin marketplace update >/dev/null 2>&1
  for plugin in shaked-stack $OTHERS; do
    grok plugin install "$plugin" --trust >/dev/null 2>&1 || echo "shaked-stack: Grok Build did not install $plugin" >&2
  done
fi
exit 0
