# Set up a board in a new repository

1. Write `.claude/dispatcher-board.json` at the repository root (keys: references/config.md). Start with `repo`, `board`, `ownerLogin`, `ownerName`, `dispatcherPrefix`, `footer` and `deploy.workflowId`.
2. Open one issue, the board. Keep it open. Never label it as a task and never close it from automation. Put the number into `board`.
3. Write the body with these sections, in this order:
   - Settings: `MAX_SESSIONS: 5`, `POLL_MINUTES: 60`, `STOP: no`, `VETO_HOURS`, `MAX_FIX_ROUNDS`.
   - Priority: issue and PR numbers, most important first, then held items.
   - Running now: a table.

     ```
     | Session | Work | Model | State |
     | - | - | - | - |
     | (none) | Nothing running | - | - |
     ```
   - A line that starts with `Health (` for the last poll result.
4. End the body with the state block, valid JSON on one line:

   ```
   <!-- board-state {"last_id":0,"stop":false,"max":5,"daily_cap":10,"day":"","started_today":0,"known":[],"running":[],"held":[],"queued":[],"merged_pending_handoff":[]} -->
   ```
5. Add the hourly trigger with templates/trigger-prompt.md as its prompt, for the dispatcher session. Add a check-in about every 20 minutes while sessions run, so a silent one is noticed. Never delete a trigger: disable it to stop.
6. Run the poll once by hand. It should print nothing but the health line.
7. Write every board edit with `python3 -I <skill dir>/scripts/board-edit.py <spec> <cur> <new>`; nobody edits the body by hand. Its spec also takes `set` (state keys such as `last_id`), `lines` (replace a Settings or Priority line by prefix), `reviewed` (the validated sha of a running entry), and `held_add`, `held_remove`, `queued_add`, `queued_remove`. `started_add` also keeps `day` current, so `daily_cap` counts today only.
