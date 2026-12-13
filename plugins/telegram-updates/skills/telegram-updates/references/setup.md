# Setup (manual steps for the owner)

Only the owner does these steps; see Never in [SKILL.md](../SKILL.md). No step prints, reads or writes a secret value in a file or a chat: only the NAMES appear here.

## 1. Create the bot and find the chat

In Telegram, talk to `@BotFather`, send `/newbot` and follow the prompts. Then send any message to the new bot (or add it to a private group) and find the chat id with a Telegram id bot or the Bot API `getUpdates` call in your own browser. Keep the token and the chat id out of any chat with an agent.

## 2. Store the two secrets

In the repository: Settings, Secrets and variables, Actions, New repository secret. Add:

- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_CHAT_ID`

For the `direct` transport on your own machine, export the same two names in your shell profile or a secrets manager instead. Other `TELEGRAM_*` names work if `tokenEnv` and `chatEnv` say so.

## 3. Copy the workflows

Copy from this plugin:

- `examples/notify-labels.yml` and `examples/notify-dispatch.yml` to `.github/workflows/`
- the whole `skills/telegram-updates` folder to `.github/telegram-updates/`

`notify-labels.yml` sends needs-you when you add the needs-you label (default `owner`; keep the name in its `if:` line equal to `telegram.labels.needsYou`). `notify-dispatch.yml` sends handoff, incident or status when run with a kind and an item number. Both read with the built-in token only (read scopes) and check out the default branch, never PR code. For an organization repository, put your login in place of `github.repository_owner`.

## 4. Turn it on

Set in `.claude/stack.json` on the default branch:

```json
{"ownerLogin": "<your login>", "telegram": {"enabled": true, "transport": "actions"}}
```

Use `"transport": "direct"` to send from your own machine instead.

## 5. Dry run

Check the text first: `NOTIFY_DRY_RUN=1 python3 -I <skill dir>/scripts/notify.py --kind incident --item 1 --title "Setup check"`. With `actions` it also needs the run list, so try `direct` first. Sending with `direct` needs a Unix system (`fcntl`).

## Turn it off

Set `enabled` to `false`, or turn a kind off in `kinds`. To stop everything at once, delete the two secrets or revoke the token with `@BotFather` (`/revoke`).

## If no message arrives

Read the printed line.

- `skipped: disabled`: set `enabled` and the kind in `kinds`. `no Telegram secrets`: not set where the script runs (fork PRs never get them).
- `quiet hours`, `rate`, `duplicate` or a `skip <reason>` from `needs_you.py`: working as set; see [rules.md](rules.md).
- `could not read runs`: the workflow lacks `actions: read`, or `NOTIFY_WORKFLOW_FILE` names another file.
- `failed: HTTP 401`: the token is wrong or revoked. `400` or `403`: the chat id is wrong, or you never messaged the bot. Still nothing: send `/start` to the bot again and check the chat is not muted.
