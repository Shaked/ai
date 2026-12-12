# Setup (manual steps for the owner)

Only the owner does these steps; see Never in [SKILL.md](../SKILL.md). No step prints, reads or writes a secret value in a file or a chat: only the NAMES appear here.

## 1. Create the bot

In Telegram, talk to `@BotFather`, send `/newbot` and follow the prompts. Keep the token it gives you private.

## 2. Find the chat

Send any message to your new bot (or add it to a private group). Find the chat id with a Telegram id bot or the Bot API `getUpdates` call in your own browser. Do not paste it in a chat with an agent.

## 3. Store the two secrets

In the repository: Settings, Secrets and variables, Actions, New repository secret. Add:

- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_CHAT_ID`

For the `direct` transport on your own machine, export the same two names in your shell profile or a secrets manager instead. Other `TELEGRAM_*` names work if `tokenEnv` and `chatEnv` say so.

## 4. Copy the workflows

Copy from this plugin:

- `examples/notify-labels.yml` and `examples/notify-dispatch.yml` to `.github/workflows/`
- `skills/telegram-updates/scripts/notify.py` and `needs_you.py` to `.github/telegram-updates/`

`notify-labels.yml` sends needs-you when you add the needs-you label (default `owner`; keep the name in its `if:` line equal to `telegram.labels.needsYou`). `notify-dispatch.yml` sends handoff, incident or status when run with a kind and an item number. Both read with the built-in token only (read scopes) and check out the default branch, never PR code. For an organization repository, put your login in place of `github.repository_owner`.

## 5. Turn it on

Set in `.claude/stack.json` on the default branch:

```json
{"ownerLogin": "<your login>", "telegram": {"enabled": true, "transport": "actions"}}
```

Use `"transport": "direct"` to send from your own machine instead.

## 6. Dry run

Check the text first, on your machine:

```sh
NOTIFY_DRY_RUN=1 python3 -I <skill dir>/scripts/notify.py --kind incident --item 1 --title "Setup check"
```

With `actions` a dry run also needs the run list, so try it as `direct` first, or set `NOTIFY_DRY_RUN: "1"` in a workflow step's `env` for one run. Sending with `direct` needs a Unix system (`fcntl`).

## Turn it off

Set `enabled` to `false`, or turn a kind off in `kinds`. To stop everything at once, delete the two secrets or revoke the token with `@BotFather` (`/revoke`).

## If no message arrives

1. Read the printed line. `skipped: disabled`: set `enabled` and the kind in `kinds`.
2. `skipped: no Telegram secrets`: the secrets are not set where the script runs (fork PRs never get them).
3. `skipped: quiet hours`, `rate`, `duplicate` or a `skip <reason>` from `needs_you.py`: working as set; see [rules.md](rules.md).
4. `skipped: could not read runs`: the workflow lacks `actions: read`, or `NOTIFY_WORKFLOW_FILE` names another file.
5. `failed: HTTP 401`: the token is wrong or revoked. `HTTP 400` or `403`: the chat id is wrong, or you never messaged the bot.
6. Still nothing: send `/start` to the bot again and check the chat is not muted.
