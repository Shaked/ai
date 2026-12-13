# A web app's own runtime numbers

The service does not take request numbers from other apps. An app that wants them keeps a rollup in its own database:
- One row per hour and route template (`GET /items/:id`, never the real path), with counts by status class, cold starts,
  time sums and a fixed histogram of 65 latency buckets.
- Write the row after the answer is sent, and only when the request already used the database. A request that used no
  query waits in memory for the next one that does, so a health check never wakes the database.
- A failed write never changes the answer. A setting turns the write off.
- Move rows older than 14 days into a daily table. Delete daily rows after 400 days.
