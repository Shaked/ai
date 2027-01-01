#!/bin/sh
# Installs shaked-stack and pstack for each of Claude Code, Codex and Grok Build that is on this machine.
# Safe to run again: it then updates them.
set -u
SOURCE=Shaked/ai
REF=stack
if command -v claude >/dev/null 2>&1; then
  claude plugin marketplace add "$SOURCE@$REF" >/dev/null 2>&1
  claude plugin marketplace update shaked-stack >/dev/null 2>&1
  for plugin in pstack shaked-stack; do
    claude plugin install --scope user "$plugin@shaked-stack" >/dev/null 2>&1
    claude plugin update --scope user "$plugin@shaked-stack" >/dev/null 2>&1
    claude plugin list --json 2>/dev/null | grep -q ""$plugin@shaked-stack""       || echo "shaked-stack: Claude Code did not install $plugin" >&2
  done
fi
if command -v codex >/dev/null 2>&1; then
  codex plugin marketplace add "$SOURCE" --ref "$REF" >/dev/null 2>&1
  codex plugin marketplace upgrade shaked-stack >/dev/null 2>&1
  for plugin in pstack shaked-stack; do
    codex plugin add "$plugin@shaked-stack" >/dev/null 2>&1 || echo "shaked-stack: Codex did not install $plugin" >&2
  done
fi
if command -v grok >/dev/null 2>&1; then
  copy="${XDG_DATA_HOME:-$HOME/.local/share}/shaked-stack"
  if [ -d "$copy/.git" ]; then git -C "$copy" pull -q --ff-only
  else git clone -q --depth 1 --branch "$REF" "https://github.com/$SOURCE" "$copy"; fi
  grok plugin marketplace add "$copy" >/dev/null 2>&1
  grok plugin marketplace update >/dev/null 2>&1
  for plugin in pstack shaked-stack; do
    grok plugin install "$plugin" --trust >/dev/null 2>&1 || echo "shaked-stack: Grok Build did not install $plugin" >&2
  done
fi
exit 0
