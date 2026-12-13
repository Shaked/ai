Without a board, skip steps 4 and 6. Else write `.claude/dispatcher-board.json` from the same answers: `repo`, `ownerLogin`, `ownerName`, `footer`, `models`, and only keys listed in the dispatcher-board skill's references/config.md. An existing file is kept; the board number is added in step 6.

`models` takes the tier names for `poll`, `child` and `validator` (the board config resolves them through `.claude/stack.json`). Add `labels` only when the owner wants other names. Leave out unanswered keys. Never write a key that starts with `allow`.
