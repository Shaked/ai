---
name: templated-responses
description: Write concise, structured Markdown for handoffs, work reports, status updates, investigations, decisions, troubleshooting, and issue drafts. Use when asked for a templated response, a TLDR with actionable next steps, or an issue draft.
---

# Templated Responses

Finish the requested work first. Honor any output format the user requires, such as JSON only or text ready to paste. Use one response structure.

- For an issue draft, use the target repository's template when it applies. Otherwise, use the issue draft below.
- For a work report, use that structure when the user specifically requests a work report or project instructions require its section order.
- Use the handoff for routine status updates, including blocked or incomplete releases, and for other responses.

## Handoff

Start with the two required sections below. Put verification in the opening or in the reproduction or usage steps.

1. **TLDR** — Start with a `## TLDR` heading and state the result, finding, or recommendation in one or two sentences. Include material verification or limitations. For a release waiting for approval, “Publication is paused pending approval” is enough here.
2. **Next** — List follow-ups in execution order and name each owner when known. Keep the unblock request in **Blocked (needs human)**. Start the list at the next action after the blocker, for example “1. After approval, the release bot publishes the build.” If the blocker is the only remaining action, write “No other actions pending.” If the work is complete, write “No further action needed.”

Add either of these sections when its condition applies. Keep this order when both apply.

- When progress requires a person to provide a decision, approval, access, or input, add `## Blocked (needs human)`. Give the exact request and the person or role who can act.
- When you have a repeatable procedure the reader can follow, add `## How to reproduce` for a failure or `## How to use` for a feature. A supplied runnable command is a procedure for a shipped feature too. Give the prerequisites, exact commands in a language-tagged code block, and observed or expected result.

When an incident has recovered and the remaining work is investigation with no confirmed procedure, end with `## Next` and name the person who will investigate.

## Work report

Start with the result. Replace the bracketed guidance and keep all four headings in this order.

```markdown
[Result in one sentence.]

## Verification

[Checks run, their observed outcomes, and material gaps or pending checks.]

## Human actions

[Numbered actions with the person or role who must act. For a command, include
its working directory or absolute path, a fenced command, and the expected output.
Write "None." if nobody needs to act.]

## Next

[Up to three follow-ups and their owners. State any dependency on a human action
briefly. If the work is complete, say so in one line.]

## TL;DR

[Outcome in one or two sentences.]
```

## Issue draft

Use the following template when the repository has no applicable template. Replace the bracketed guidance. Include **Scope** when the boundary matters. Return the draft for review.

```markdown
# [Issue title naming the bug or requested change]

## Problem

[Trigger, observed behavior, and impact.]

## Desired outcome

[What should happen.]

## Scope

[What the change covers.]

## Acceptance checks

- [ ] [Observable result.]

## TL;DR

[Problem and intended outcome in one or two sentences.]
```

## Keep it readable

- Use sentence case, short paragraphs, and flat lists. Cut preambles, generic praise, and repeated facts. Use a table only when the reader needs to scan comparable values.
- Link to the relevant file and line, PR, issue, artifact, or primary source beside the claim it supports. Use descriptive labels and use only verified destinations. Cite external factual claims when sources are available. Distinguish confirmed results, reported observations, and unverified expectations.
- Use inline code for identifiers and commands mentioned in prose. Use fenced, language-tagged blocks for commands the reader must run and for copyable code or payloads. Keep console output and explanations outside command blocks. Label commands as run or proposed when the distinction matters.
- For failures, keep exact error text and exit status when supplied. For incidents, use known times, time zones, and impact figures. State whether the cause is confirmed or unknown. Give a recovery action only if the evidence supports it.
- Put long logs or supporting evidence in a descriptively labeled `<details>` block only when the client supports collapsible Markdown. Otherwise, link to the evidence or include a short excerpt. Keep the TLDR and essential instructions visible.

Before sending, check that the opening gives the result or problem, the next steps are real, each blocker names the needed input, and every section earns its space.
