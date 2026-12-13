---
name: metrics-emit
description: >-
  Join a central metrics service with a repository: the one-line change, the event shape and its caps, what never goes
  in, the dry run. Use when a repository should show up in the metrics service or its events look wrong.
---

# Emit metrics

A central metrics service stores events about CI runs, merges, deploys, speed stages and production errors, and answers
questions about them. A repository pushes nothing. The service's own scheduled workflow reads the public GitHub API for
every repository on its source list. Joining means one line on that list.
`<skill dir>` is the directory holding this file; the plugin folder is two folders above it.

## 0. Project values
Run `python3 -I <plugin dir>/scripts/metrics-config.py` (same on Claude Code and Codex). It prints four values from
`.claude/metrics.json`: `app` (the app that holds the service), `repo` (`owner/name` whose numbers are sent), `siteUrl`
(serves the admin API) and `ingestUrl` (receives event batches). `repo` falls back to `repo` in `.claude/stack.json`.
Exit 1 means a value is missing: set it and run again. Never write these values into a skill, an issue or a pull request
body from memory; read them from the script.

## 1. How a repository joins
1. Only a public repository can join. A private one would need a read token, which the service does not use.
2. Add one entry to the service's source list, by a pull request to the service's repository (`app` names it):
   `owner`, `name`, the numeric `repository_id`, and `workflows`, the exact `name:` of each workflow that gets rows.
   Read the id from the `id` field of `GET https://api.github.com/repos/<owner>/<name>`.
   Add `speed: true` only when the service knows the repository's workflow names.
3. Nothing changes in the joining repository: no workflow, no token, no permission, no secret.
4. A run of a workflow that is not listed, and every skipped or cancelled run, is only counted per UTC day. It gets no row.

## 2. The event ([details](references/event-shape.md))
Version 1: a batch `{"v": 1, "repo_id": <id>, "events": [...]}` sent with `POST` to `ingestUrl`. An event has `source`,
`kind`, `id`, `at`, `name`, `status`, `ms`, `attrs` and `link`. The unique key is repo, source, kind and `id`, so an event
sent twice is stored once. The reference holds the table of values per source, and the caps the service enforces
(its ingest code is the truth).

The ingest route accepts only the identity token of the service's own scheduled workflow, from its default branch.
A project never posts by hand and never creates a token or a secret for this.

## 3. What never goes in
Secrets, tokens, user data (names, emails, ids of people), real paths that hold ids, log text, commit or pull request
bodies, raw prompts and responses, and error messages (they can hold user data: send the class name and a short code). The log stays where it is:
the event holds a link to it.

## 4. An app's own runtime numbers and model calls ([rollup](references/rollup.md))
The service does not take request numbers from other apps. An app that wants them keeps an hourly rollup per route
template, tool or command in its own database. The reference has the rules.

## 5. Check it: dry run
1. The collector has `--dry-run --repo <owner/name>`: it prints the batches it would send and sends nothing. It needs
   `GITHUB_TOKEN` with read access in the environment; never print or write it. Run it for `repo` from the values, on the
   branch of your pull request. Before the new source entry exists it stops with "no listed repo matches".
2. Read the output: `repo_id` is the listed id; each event fits the table; names are the listed workflows; no link leaves
   the repository; counts are under the caps; no event holds log text or a person's data.
3. After the pull request merges, the next scheduled run stores the events, or run the collector workflow by hand. Then
   read the service's summary for that repository through its admin tools to confirm it shows up.
