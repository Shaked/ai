# The summary, line by line

`admin_metrics_summary` with `window: "24h"` and `repo` answers like this (example values):

```text
Delivery events are old: the last one is from 2026-11-26 01:10 UTC. Run https://github.com/acme/sample-app/actions/workflows/c.yml by hand.
Metrics summary for acme/sample-app, last 24 hours, as of 2026-11-26 06:00 UTC (events up to 01:10 UTC).
- Speed: 1 in 10 merges took 3 min 38 s or more from push to tested production. Limit 2 min 30 s.
  Last week 2 min 50 s. Over since 2026-11-24 14:10 UTC (7 merges).
- CI checks: 41 runs, 3 failed (7 %). Last week 9 %. Most failures: Tests, step "Install packages" (2).
  Last failure: https://github.com/acme/sample-app/actions/runs/1
- Deploys: 6 to production, none failed. Median 22 s from deploy start to live. Last week 22 s.
- Production: 1,950 requests, 0 server errors. Slowest 5 %: 120 ms or more. Last week 95 ms.
- Database: 11 MB of 1 GB (1 %).
Nothing else is over its limit.
```

- Line 1 appears only when the events are old (over 7 hours) or there are none. Then the numbers below are not current.
- The header line says the repo, the window and the time of the newest event.
- Each `- ` line is one area: Speed, CI checks, Deploys, Production, Database. It gives the number, the limit when there
  is one, last week's value, and since when it is over.
- "1 in 10 ... or more" is the 90th percentile. "Slowest 5 %" is the 95th. Both are nearest-rank values.
- The last line says whether anything is over its limit.
- The same facts come as `findings`: `area`, `text`, `value`, `unit`, `limit`, `baseline` (last week), `over`, `since`,
  `count_over`, `link`. Copy numbers into an issue from these, not from your own arithmetic. A `link` that starts with `/`
  is relative to `siteUrl`: write it in full before it goes into an issue.
