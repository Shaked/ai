# Telegram

Only on yes. Copy nothing. Print the paths of the two example workflows (`plugins/telegram-updates/examples/notify-labels.yml` and `notify-dispatch.yml`) and the owner's manual step: store `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` in the repository settings (telegram-updates references/setup.md). Then run a dry run.
Never read, print or write a secret value; only these two names appear in chat or files.

- Dry run, on the owner's machine: copy `.claude/stack.json` to a temporary file, set `"enabled": true` and `"transport": "direct"` in its `telegram` section, then run `NOTIFY_DRY_RUN=1 python3 -I '<telegram-updates skill dir>/scripts/notify.py' --config '<temp file>' --kind incident --item 1 --title 'Setup check'` (`actions` cannot preview outside a workflow). Delete the temporary file.
- Set `notify` in the board config only when the owner names `label` or `workflow`.
