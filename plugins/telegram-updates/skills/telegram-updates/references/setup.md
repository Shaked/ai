# Setup (manual steps for the owner)

Only the owner does these steps ([SKILL.md](../SKILL.md) Never). Only secret NAMES appear here.

## 1. Create the bot and find the chat

In Telegram, send `/newbot` to `@BotFather` and keep the token private. Message the bot (or add it to a private group), then find the chat id with a Telegram id bot or the Bot API `getUpdates` call in your own browser. Do not paste either in a chat with an agent.

## 2. Store the two secrets

In the repository: Settings, Secrets and variables, Actions, New repository secret: `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`.
For `direct` on your own machine, export the same names in your shell profile or a secrets manager. Other `TELEGRAM_*` names work if `tokenEnv` and `chatEnv` say so.

## 3. Copy the workflows

- `examples/notify-labels.yml` and `examples/notify-dispatch.yml` to `.github/workflows/`
- `scripts/notify.py` and `needs_you.py` (under `skills/telegram-updates/`) to `.github/telegram-updates/`

`notify-labels.yml` sends needs-you when you add the needs-you label (default `owner`; keep the name in its `if:` line equal to `telegram.labels.needsYou`). `notify-dispatch.yml` sends handoff, incident or status when run with a kind and an item number. Both use the built-in read-only token and check out the default branch, not PR code. For an organization repository, use your login instead of `github.repository_owner`.

## 4. Turn it on

Set in `.claude/stack.json` on the default branch (`"transport": "direct"` sends from your own machine instead):

```json
{"ownerLogin": "<your login>", "telegram": {"enabled": true, "transport": "actions"}}
```

## 5. Dry run

```sh
NOTIFY_DRY_RUN=1 python3 -I <skill dir>/scripts/notify.py --kind incident --item 1 --title "Setup check"
```

With `actions` a dry run also needs the run list: try `direct` first, or set `NOTIFY_DRY_RUN: "1"` in a workflow step's `env`. `direct` needs a Unix system (`fcntl`).

## Turn it off

Set `enabled` to `false` or turn a kind off in `kinds`. To stop everything, delete the two secrets or revoke the token (`@BotFather`, `/revoke`).

## If no message arrives

Read the printed line.
- `disabled`: set `enabled` and the kind in `kinds`.
- `no Telegram secrets`: not set where the script runs (fork PRs never get them).
- `quiet hours`, `rate`, `duplicate` or a `skip <reason>`: working as set ([rules.md](rules.md)).
- `could not read runs`: the workflow lacks `actions: read`, or `NOTIFY_WORKFLOW_FILE` names another file.
- `HTTP 401`: the token is wrong or revoked. `HTTP 400` or `403`: wrong chat id, or you never messaged the bot.
- Still nothing: send `/start` to the bot again; check the chat is not muted.
