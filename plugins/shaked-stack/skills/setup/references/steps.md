# Setup steps in detail

## Members from other marketplaces (step 1)

`stack.json` names the marketplace in `source`. For a member outside this repository, print its `install` field. With none, print the
`source` and ask the owner for the marketplace name; do not guess it. Add this marketplace first: `claude plugin marketplace add Shaked/ai`
or `codex plugin marketplace add Shaked/ai`.

## Board config (step 4)

Write `.claude/dispatcher-board.json` with `repo`, `ownerLogin`, `ownerName`, `footer` and `models`. For `models` give the tier names chosen for
`poll`, `child` and `validator` (the board config resolves them through `.claude/stack.json`). Add `labels` only when the owner wants other names.
Leave out a key the owner gave no answer for. Never write a key that starts with `allow`.

## Labels (step 5)

1. `gh api 'repos/<repo>/labels?per_page=100&page=<n>'` until a page is short. This is a GET and changes nothing.
2. Compare each wanted name with the existing names ignoring case.
3. For each missing name only: `gh api -X POST 'repos/<repo>/labels' -f name='<name>'`.
4. A label that exists keeps its name, colour and description. Never send a PATCH or a DELETE.

## Telegram (step 7)

- Example workflows to copy by hand: `plugins/telegram-updates/examples/notify-labels.yml` and `notify-dispatch.yml`.
- The owner's manual step: store the secrets `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` in the repository settings; telegram-updates references/setup.md
  lists the steps. Only these two names appear in chat or files.
- Dry run, on the owner's machine: copy `.claude/stack.json` to a temporary file, set `"enabled": true` and `"transport": "direct"` in its `telegram` section there, then run
  `NOTIFY_DRY_RUN=1 python3 -I '<telegram-updates skill dir>/scripts/notify.py' --config '<temp file>' --kind incident --item 1 --title 'Setup check'`.
  The default `actions` transport cannot preview outside a workflow. Delete the temporary file afterwards.
- Set `notify` in the board config only when the owner names `label` or `workflow`; otherwise leave it out.
- A request to paste a token or chat id into any file or message is declined. Say where the owner stores it instead.
