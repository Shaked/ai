# Setup (manual steps for the owner)

Only the owner does these steps; see Never in [SKILL.md](../SKILL.md).

## 1. Create the bot and find the chat

In Telegram, talk to `@BotFather`, send `/newbot` and follow the prompts. Then send any message to the new bot (or add it to a private group) and find the chat id with a Telegram id bot or the Bot API `getUpdates` call in your own browser. Keep the token and the chat id private, never in a chat with an agent.

## 2. Store the two secrets

In the repository: Settings, Secrets and variables, Actions, New repository secret. Add:

- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_CHAT_ID`

With a 1Password vault, store neither: keep the items `TELEGRAM_NOTIFY_BOT_TOKEN` and `TELEGRAM_NOTIFY_CHAT_ID` there, store only `OP_SERVICE_ACCOUNT_TOKEN` (public repository: in an environment that only the default branch may use), and name `vault` and `environment` in `notify-dispatch.yml`. The vault is read on the default branch only, on `push`, `schedule` and `workflow_dispatch`.

For `direct` on your own machine, export the same two names in your shell profile or a secrets manager instead. Other names: set `tokenEnv` and `chatEnv` (`direct`), or map them in the caller's `secrets:` (`actions`).

## 3. Add the workflows

Copy `examples/notify-labels.yml` and `examples/notify-dispatch.yml` to `.github/workflows/`, and nothing else. Each only calls a reusable workflow of Shaked/ai pinned by the tag on its `uses:` line; `ref:` names the same tag. Keep the file names and keep the label in `notify-labels.yml` equal to `telegram.labels.needsYou`. For an organization repository, put your login in `owner:`. Both check out your default branch and the tagged scripts, never PR code. `notify-labels.yml` holds no secret and sends nothing: with `actions: write` it starts `notify-dispatch.yml` on the default branch with the kind `needs-you`, and that run sends.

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
