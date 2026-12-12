---
name: setup
description: >
  Set up the shaked-stack bundle in a host repository: list member plugins, write a role-to-model
  config and the always-applied model rule. Use when the owner asks to set up, check or change
  the stack or its model roles.
---

# Stack setup

Sets up the stack in the host repository. `<skill dir>` is the directory holding this file. Steps 4 to 7 come in a later release.

Change files only when the owner asks in this session. Never widen a permission, never set an audience, never edit the owner's global instructions.

## 1. Members

Read `stack.json` at the plugin root. List each member as installed, missing or optional
(mark `planned` ones). Print the install lines for the runtime in use. Install nothing yourself.

## 2. Ask

Use the question tool, one question per call: repository, owner login, owner name,
and any tier change. Skip what the owner already gave.

## 3. Config

```sh
python3 -I <skill dir>/scripts/stack-config.py init --repo "<repo>" --owner-login "<login>" --owner-name "<name>"
```

This writes `.claude/stack.json` ([references/config.md](references/config.md)).
It never overwrites. If the file exists, show the missing keys and ask before any edit.

## 8. Model rule

Skills name roles only: poll, child, validator, planner
([references/model-roles.md](references/model-roles.md)). Run check first; create `.claude/rules/` if missing. Write the rule:

```sh
python3 -I <skill dir>/scripts/stack-config.py render-rule > .claude/rules/stack-models.md
```

Codex: add `--runtime codex` and write `.agents/stack-models.md` (create `.agents/` if missing).

## 9. Check

Run `python3 -I <skill dir>/scripts/stack-config.py check`. Report in a few lines: members found,
files written, `ok` or the `ERR:config` lines, and anything the owner must fill in.
