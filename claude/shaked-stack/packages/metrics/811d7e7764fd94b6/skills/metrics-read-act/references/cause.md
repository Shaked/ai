# Find the cause

For each problem call `admin_metrics_events`, newest first, `since` the window start, `limit` 20. It has no `repo` filter:
for `ci`, `speed` and `deploy` rows keep only those whose `link` starts with `https://github.com/<repo>/`. A `prod` row has
no link: read its `name` (route), `status` and `attrs` (`error`, `code`, `region`, `tool`).

| Area | Filters |
|---|---|
| Speed | `source: speed`, `status: over` |
| CI checks | `source: ci`, `kind: run`, `status: failure` (then again with `timed_out`) |
| Deploys | `source: deploy`, `name: Production`, `status: failure` |
| Production | `source: prod` |

For a CI run read the failed step only: `get_job_logs` with `run_id`, `failed_only: true`, `return_content: true`,
`tail_lines: 100`. A full job log can be about 1 MB. Name exactly one cause, with its evidence:

| Cause | Evidence |
|---|---|
| slow setup step | the failed or slowest step installs, downloads or starts something, far above its usual time |
| flaky test | the same commit has a later attempt of the same run (`<run id>.2`) that passed |
| real failure | the error is in the project's own code or test, and it fails on every attempt |
| slow external service | the log shows a timeout or an error status from a host the project does not run |
| more traffic | the Production line's request count is well above the days before (summary with a longer `window`) |
| unknown | none of the above fits. Say what you checked |
