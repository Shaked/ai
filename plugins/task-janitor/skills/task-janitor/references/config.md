# Config

The scripts find the host root from `$CLAUDE_PROJECT_DIR`, else by walking up from the working folder to the first folder with
`.claude/task-janitor.json` or `.claude/stack.json`. A missing file or key means the default. A broken file, an unknown key or a key of
the wrong type stops a script with exit 2 and names the key. A key that starts with `allow` is refused.

`.claude/stack.json` supplies `repo` and `ownerName` (shared with the other stack members). `.claude/task-janitor.json` may set them too and wins.

| Key | Default | Use |
|---|---|---|
| `repo` | empty | `owner/name` for the GitHub search in `fetch`. The repository owner's login also counts as a trusted commenter |
| `ownerName` | `the owner` | The owner's name in findings and in the owner patterns (the owner's comments count as answers) |
| `reportIssue` | not set | Whole number. The standing issue the `/janitor` summary is posted on; not set: print it and post nothing |
| `dispatcherIssue` | not set | Whole number. The issue that queues work for the dispatcher; named in the summary |
| `boardIssue` | not set | Whole number. The dispatcher board: its `board-state` line and "Running now" rows say which issues run now. Not set or unreadable: a same-title close is `dispatcher`, never `allowed` |
| `manualTestsIssue` | not set | Whole number. The issue whose tests are optional on the status board |
| `replyLint` | not set | A path from the host root to a module that exports `lint(text, options)` and returns findings with a `rule`. Not set: the report says "Reply style: not checked" |

Fixed conventions, not settings: the labels `held`, `owner`, `parked`, `cleanup`, `weekly`, `reply-style-fail`, `epic`, `task`, `dispatch`,
`janitor`, `tracker`; the markers `CLAIM`, `HANDOFF`, `RELEASE`; the files not counted as code (`IGNORED_FILES` in `scripts/janitor.mjs`).

Example `.claude/task-janitor.json`:

```json
{
  "reportIssue": 12,
  "boardIssue": 5,
  "replyLint": "scripts/reply-lint.mjs"
}
```
