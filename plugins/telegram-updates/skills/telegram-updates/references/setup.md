# Setup (manual steps for the owner)

An agent never does these steps. It never creates a bot, reads, prints or writes a secret, or changes the chat.

## 1. Bot

In Telegram, talk to `@BotFather`, send `/newbot` and follow the prompts. Keep the token it gives you private.

## 2. Chat

Send any message to your new bot (or add it to a private group). Find the chat id with a Telegram id bot or the Bot API `getUpdates` call in your own browser. Do not paste it in a chat with an agent.

## 3. The two secrets

Store the values under these NAMES, wherever `notify.py` runs:

- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_CHAT_ID`

For the `direct` transport, export them in your own shell profile or a secrets manager on that machine. For GitHub Actions (later step), add them as repository secrets in Settings, Secrets and variables, Actions. Other `TELEGRAM_*` names work if `tokenEnv` and `chatEnv` say so.

## 4. Turn it on

Set `"telegram": {"enabled": true, "transport": "direct"}` in `.claude/stack.json`. Check the text first:

```sh
NOTIFY_DRY_RUN=1 python3 -I <skill dir>/scripts/notify.py --kind incident --item 1 --title "Setup check"
```

Sending needs a Unix system (it locks the state file with `fcntl`); a dry run works anywhere.

## Turn it off

Set `enabled` to `false`, or turn a kind off in `kinds`. To stop everything at once, delete the two secrets or revoke the token with `@BotFather` (`/revoke`).

## If no message arrives

1. Read the printed line. `skipped: disabled`: set `enabled` and the kind in `kinds`.
2. `skipped: no Telegram secrets`: the variables are not set where the script runs.
3. `skipped: quiet hours`, `rate` or `duplicate`: working as set; see [rules.md](rules.md).
4. `failed: HTTP 401`: the token is wrong or revoked. `HTTP 400` or `403`: the chat id is wrong, or you never messaged the bot, or it was removed from the group.
5. `failed: URLError` or `TimeoutError`: the machine cannot reach Telegram.
6. Still nothing: send `/start` to the bot again and check the chat is not muted.
