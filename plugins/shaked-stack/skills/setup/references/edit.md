# Edit

Print `.claude/stack.json`. Ask only what the owner changes, current answers as defaults. Per answer:

`python3 -I '<skill dir>/scripts/stack-config.py' set '<key>' '<value>'`

Keys (on or off): `telegram`, `telegram.kinds.<kind>`, `members.<name>`. Others: `repo` (also the board config), `assistants.<name>` (roles or `off`), `roles.<role>.tier`, `.effort`, `.fallback` (`none` drops it), `reply.max_words`, `reply.max_lines`. Codex: add `--runtime codex`.

Telegram on: [telegram.md](telegram.md). Member on: rerun `session`; `permissions`: [permissions.md](permissions.md). Board on: steps 4 and 6. Board off: the owner sets `STOP: yes` on the board and disables, never deletes, its scheduled task.
