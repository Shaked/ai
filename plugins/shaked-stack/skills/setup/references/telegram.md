# Telegram

Only on yes. Copy nothing. Print the two example workflow paths and the owner's manual step with the two secret names. Then run a dry run.
Never read, print or write a secret value; if asked to put one in a file, refuse and give the names only.

- Example workflows to copy by hand: `plugins/telegram-updates/examples/notify-labels.yml` and `notify-dispatch.yml`.
- The owner's manual step: store the secrets `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` in the repository settings; telegram-updates references/setup.md lists the steps. Only these two names appear in chat or files.
- Dry run, on the owner's machine: copy `.claude/stack.json` to a temporary file, set `"enabled": true` and `"transport": "direct"` in its `telegram` section there, then run `NOTIFY_DRY_RUN=1 python3 -I '<telegram-updates skill dir>/scripts/notify.py' --config '<temp file>' --kind incident --item 1 --title 'Setup check'`. The default `actions` transport cannot preview outside a workflow. Delete the temporary file afterwards.
- Set `notify` in the board config only when the owner names `label` or `workflow`; otherwise leave it out.
