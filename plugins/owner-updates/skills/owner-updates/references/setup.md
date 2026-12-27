# Setup (manual steps for the owner)

Only the owner does these steps; see Never in [SKILL.md](../SKILL.md).

## 1. Create the bot and find the chat

In Telegram, send `/newbot` to `@BotFather`. Then message the new bot and find the chat id with the Bot API `getUpdates` call in your browser. Keep the token and the chat id private, never in a chat with an agent.

## 2. Store the two secrets

Add as repository secrets:

- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_CHAT_ID`

With 1Password, set only `OP_SERVICE_ACCOUNT_TOKEN`. Name the vault containing `TELEGRAM_NOTIFY_BOT_TOKEN` and `TELEGRAM_NOTIFY_CHAT_ID` in the sender. For public repositories, restrict its environment to the default branch.

For `direct` on your own machine, export the same two names in your shell profile or a secrets manager instead. Other names: set `tokenEnv` and `chatEnv` (`direct`), or map them in the caller's `secrets:` (`actions`).

## 3. Add the workflows

Copy `examples/notify-labels.yml` and `examples/notify-dispatch.yml` to `.github/workflows/`, and nothing else. Each calls a workflow of Shaked/ai pinned by tag; `ref:` names the same tag. Keep file names and run names for deduplication. Match the label in `notify-labels.yml` equal to `telegram.labels.needsYou`. For an organization repository, put your login in `owner:`. Use `pull_request` for labels. Forks cannot relay. Neither workflow runs PR code. `notify-labels.yml` holds no secret: it starts `notify-dispatch.yml` on the default branch, which sends.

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
