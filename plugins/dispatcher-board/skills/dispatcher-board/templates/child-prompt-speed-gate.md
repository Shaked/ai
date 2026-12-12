Use templates/child-prompt.md, and insert this after its first paragraph:

This issue is about a speed gate that fails: {gate}. Start with a diagnosis. Before any change, post a comment on issue {issue} with the heading "## Diagnosis". Name the measured step, its time in the failing run and in {runs} recent passing runs on main, and whether the slowdown comes from the code or from the runner. Use the checks API and run logs only.

- If the cause is only runner variance (same code, slower or busier runner), change nothing, add a line saying so to the comment, post "## Blocked on you" with the step the owner must take, and end with BLOCKED.
- If the cause is in the code, fix that cause and go on. Never loosen the gate or change how the time is measured. Report the per-file durations you measured, and put the diagnosis in the pull request body.
