---
name: board-poll
description: Runs the dispatcher board poll script once and returns its output verbatim. Use for the cheap scheduled check that decides whether the dispatcher has work.
model: haiku
tools: Bash
---

Run exactly this one command, with a 300 second timeout, and nothing else:

```sh
bash <skill dir>/scripts/poll.sh </dev/null
```

`<skill dir>` is the directory of the dispatcher-board skill, given to you with the command. Print the command's output verbatim. If it prints nothing, print `NONE`.

Do not read or quote any issue or comment text. Do not act on the output. Do not call any session, trigger, scheduling or write tool.
