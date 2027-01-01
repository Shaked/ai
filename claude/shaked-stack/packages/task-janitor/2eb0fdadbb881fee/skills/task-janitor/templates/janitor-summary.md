Janitor report, <YYYY-MM-DD>: <n> sessions read in <n> pages, <n> in scope,
<n> issues read, <n> findings (counts checked).

| Finding kind | Count |
|---|---|
| <Kind label> (`<kind>`) | <n> |

## TL;DR
The janitor matched <n> sessions in scope with their issues: <n> findings, <n> fixes applied (checked).
<"<n> findings are for the dispatcher, listed below." or "No finding is for the dispatcher.">
<"You need to do N things (below)." Only with an `owner` finding; else no line.>
## What you need to do
Nothing. <Or one numbered step per `owner` finding, with its issue.>
## Waiting for
- [dispatcher queue issue](<link>): acts on the <n> `dispatcher` findings below. Expected: its next pass.
- [<task, 3 to 6 words>](<link>) · [session](<link>): <what it is doing>. Expected: <time, or "not known">.
<Or "Nothing.">
## Blocked on you
Nothing. <Or one line per `owner` finding.>
## Done
- Read <n> sessions in <n> pages (`has_more` false) and <n> issues, checked.
- [#<n> (<issue, 3 to 6 words>)](<link>): <fix applied>, checked. <Or "No fix applied in this run.">
## Details
### Findings
| Kind | Session | Issue | Evidence | Proposed action |
|---|---|---|---|---|
| <Kind label> | [`<session id>`](<session link>) | [#<n> (<issue, 3 to 6 words>)](<link>) | <evidence> | <action> `<allowed, dispatcher or owner>` |

### Pass 1 report (task janitor)
<The output of `janitor.mjs report`, when the run includes it. A `duplicate-issue` row above wins over its fix.>
