#!/usr/bin/env bash
# Prints the one password field of a 1Password item. Usage: vault.sh <vault> <item title>. Needs op, jq and OP_SERVICE_ACCOUNT_TOKEN.
# The caller captures the output and masks it; nothing here writes a value to a log.
set -euo pipefail
vault=$1 item=$2
[ -n "${OP_SERVICE_ACCOUNT_TOKEN:-}" ] || { echo "vault: OP_SERVICE_ACCOUNT_TOKEN is not set" >&2; exit 1; }
json=$(op item get "$item" --vault "$vault" --format json --reveal </dev/null 2>/dev/null) || {
  echo "vault: no item with the title $item could be read" >&2; exit 1; }
jq -er '[.fields[]? | select(.type == "CONCEALED" and (.value // "") != "") | .value]
  | if length == 1 and (.[0] | test("\\s") | not) then .[0] else empty end' <<<"$json" || {
  echo "vault: the item $item needs exactly one password field with a value, without spaces" >&2; exit 1; }
