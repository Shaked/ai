# Board config

Without a board, skip steps 4 and 6. Otherwise write `.claude/dispatcher-board.json` from the same answers, with `repo`, `ownerLogin`, `ownerName`, `footer` and `models`, and only keys listed in the dispatcher-board skill's references/config.md. An existing file is kept. The board number is added in step 6.

For `models` give the tier names chosen for `poll`, `child` and `validator` (resolved through `.claude/stack.json`). Add `labels` only when the owner wants other names. Leave out a key with no answer. Never write a key that starts with `allow`.
