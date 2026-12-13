# Setup (manual steps for the owner)

Only the owner does these steps ([SKILL.md](../SKILL.md), Never). No step prints, reads or writes a secret value: only NAMES appear.

## 1. Create the bot

In Telegram, talk to `@BotFather`, send `/newbot` and follow the prompts. Keep the token it gives you private.

## 2. Find the chat

Message your new bot (or add it to a private group), then read the chat id with a Telegram id bot or `getUpdates` in your own browser. Never paste it to an agent.

## 3. Store the two secrets

In the repository, Settings, Secrets and variables, Actions, add:

- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_CHAT_ID`

For `direct`, export the same two names on your machine. Other names work if `tokenEnv` and `chatEnv` say so.

## 4. Copy the workflows

Copy from this plugin:

- `examples/notify-labels.yml` and `examples/notify-dispatch.yml` to `.github/workflows/`
- `skills/telegram-updates/scripts/notify.py` and `needs_you.py` to `.github/telegram-updates/`

`notify-labels.yml` sends needs-you when you add the needs-you label (default `owner`; keep its `if:` name equal to `telegram.labels.needsYou`). `notify-dispatch.yml` sends handoff, incident or status for a kind and item number. Both use the built-in read token and check out the default branch, never PR code. For an organization repository, put your login in place of `github.repository_owner`.

## 5. Turn it on

Set in `.claude/stack.json` on the default branch:

```json
{"ownerLogin": "<your login>", "telegram": {"enabled": true, "transport": "actions"}}
```

Use `"transport": "direct"` to send from your own machine instead.

## 6. Dry run

Check the text first:

```sh
NOTIFY_DRY_RUN=1 python3 -I <skill dir>/scripts/notify.py --kind incident --item 1 --title "Setup check"
```

With `actions` a dry run needs the run list: try `direct` first, or set `NOTIFY_DRY_RUN: "1"` in one workflow step's `env`. `direct` needs a Unix system (`fcntl`).

## Turn it off

Set `enabled` to `false`, or turn a kind off in `kinds`. To stop all at once, delete the two secrets or `/revoke` the token with `@BotFather`.

## If no message arrives

Read the printed line.

- `skipped: disabled`: set `enabled` and the kind in `kinds`.
- `skipped: no Telegram secrets`: the secrets are not set where the script runs (fork PRs never get them).
- `skipped: quiet hours`, `rate`, `duplicate`, or a `skip <reason>` from `needs_you.py`: working as set ([rules.md](rules.md)).
- `skipped: could not read runs`: the workflow lacks `actions: read`, or `NOTIFY_WORKFLOW_FILE` names another file.
- `failed: HTTP 401`: bad or revoked token. `HTTP 400` or `403`: wrong chat id, or you never messaged the bot.
- Still nothing: send `/start` to the bot again; check the chat is not muted.
