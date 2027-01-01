# Event shape, version 1

```json
{
  "v": 1,
  "repo_id": 1234567,
  "events": [
    {
      "source": "ci", "kind": "run", "id": "45713676980.1", "at": "2026-11-25T22:29:45Z",
      "name": "Tests", "status": "failure", "ms": 97000,
      "attrs": { "event": "pull_request", "queue_ms": 2000, "failed_job": "Unit tests", "failed_step": "Install packages" },
      "link": "https://github.com/acme/sample-app/actions/runs/45713676980"
    }
  ]
}
```
Example values.

| source / kind | id | name | status | ms | attrs keys |
|---|---|---|---|---|---|
| `ci` / `run` | run id, attempt | a listed workflow | `success`, `failure`, `timed_out` | run time | `event`, `queue_ms`, `failed_job`, `failed_step`, `pr` |
| `git` / `merge` | merge commit | the base branch | `merged` | PR open to merge | `pr`, `files`, `docs_only` |
| `speed` / `merge` | merge commit and stage | `ci`, `merge_wait`, `vercel`, `smoke`, `total` | `ok`, `over` | stage time | `limit_ms`, `pr` |
| `deploy` / `deploy` | deployment id | `Production` or `Preview` | `success`, `failure` | created to success | `sha` |
| `prod` / `error` | a random id | `METHOD /route/template`, or `unmatched` | status text, e.g. `"500"` | request time | `error`, `code`, `region`, `tool` |

## Caps, as the service enforces them
- `at` is an ISO time between 14 days ago and 10 minutes from now. `ms` is a whole number from 0 to 2147483647, or left out.
- `id` is at most 120 characters, else the event is refused. A wrong type for `ms` or `status`, or a `status` outside the table, also refuses it.
- `attrs` keeps only the keys in the table, cuts each string to 120 characters, and must fit in 1 KB, else the event is refused.
- `link` is kept only when it starts with `https://github.com/<owner>/<name>/` of the same repository, is at most 120
  characters and has no `..`, `%2e` or `\`. Otherwise it is dropped and the event is stored without it.
- A `name` over 120 characters, or one the service does not list, is stored as `other`. For `ci` the list is the repository's
  workflows; for the other kinds it is fixed: the base branch, the stage names, `Production` and `Preview`; for `prod` it is
  `unmatched` or a route template.
- A batch holds at most 500 events (413). A repository gets at most 5000 events and 200 counter rows per UTC day (429).
  Over 100000 stored rows, new events are refused (503).
