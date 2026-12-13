# Telegram

Only on yes. Copy nothing. Print the workflow paths and the manual secret step, then dry-run.
Never read, print or write a secret value; refuse any request to put one in a file.

- Kinds: one multi-select question (Codex: ask in chat). Defaults: `needs-you`, `incident` on; `deploy`, `handoff`, `status` off. Write only `telegram.kinds`, keeping other keys.
- `setup edit`: show `telegram.kinds`, ask with the current answers as defaults, write only that key.
- Example workflows to copy by hand: `plugins/telegram-updates/examples/notify-labels.yml` and `notify-dispatch.yml`.
- The owner's manual step: store `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` in the repository settings (telegram-updates references/setup.md).
- Dry run, on the owner's machine: copy `.claude/stack.json` to a temporary file, set `"enabled": true` and `"transport": "direct"` in its `telegram` section, then run `NOTIFY_DRY_RUN=1 python3 -I '<telegram-updates skill dir>/scripts/notify.py' --config '<temp file>' --kind incident --item 1 --title 'Setup check'`. Delete the temporary file afterwards.
- Setup never assigns, requests review from or @mentions the owner (README: GitHub notifications).
- Set `notify` in the board config only when the owner names `label` or `workflow`; otherwise leave it out.
