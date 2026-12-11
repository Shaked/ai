# Owner questions

## What goes to the owner

Only these:

- money
- secrets
- deleting data
- what users see
- a dated written decision
- anything labelled owner

## How to ask

Use the question tool, one question per call.

- The first line says the answer is needed and what happens without one.
- The recommended option comes first.
- Each option says exactly what the dispatcher will do if it is chosen.

Example first line: `Answer needed: the retention change waits until you reply; nothing else is blocked.`

If the runtime has no question tool, post the question as a board comment with the same shape and say so.

## Everything else

Decide it. Ask in the turn the item starts to wait. Post a DECISION comment with the choice, the reason and a veto window of `VETO_HOURS`. Say how to stop it: the owner comments `VETO <issue number>` within `VETO_HOURS` of the DECISION comment's start time. Post the DECISION comment in the turn the item starts to wait. When the window ends the poll prints `DUE:<issue>` and the dispatcher acts.
