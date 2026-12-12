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
   <!-- board-state {"last_id":0,"stop":false,"max":5,"daily_cap":10,"day":"","started_today":0,"known":[<board number>],"running":[],"held":[],"queued":[]} -->
   ```
5. Add the hourly trigger with templates/trigger-prompt.md as its prompt, for the dispatcher session. Add a check-in about every 20 minutes while sessions run, so a silent one is noticed. Never delete a trigger: disable it to stop.
6. Run the poll once by hand. It prints `NEW:<n>` for each open issue and `FILL:<max>`. Add those issues with `known_add` before starting anything.
7. Edit the board only with board-edit.py; its docstring lists the spec keys.
