---
name: templated-responses
description: Write concise, structured Markdown final responses for implementation handoffs, status updates, investigations, decisions, and troubleshooting. Use when asked for a templated response or a TLDR with actionable next steps.
---

# Templated Responses

Apply this format to the final response. Finish the requested work first. Honor any output format the user requires, such as JSON only or text ready to paste.

## Response structure

Use these sections in order, keeping the outcome, essential facts, and required decisions visible.

1. **TLDR** — Lead with what changed, what you found, or what you recommend, in one or two sentences. Include verification status or a limitation the reader must know.
2. **Next** — List remaining actions in a numbered list, in execution order. Start each item with a verb; name the owner or prerequisite when it matters. Put human-only requests in the blocker section only. If the blocker is the only remaining action, write “No other actions pending.” If the work is complete, write “No further action needed.”
3. **Blocked (needs human)** — Include only when progress needs a human decision, approval, access, or input. State what is blocked, who can unblock it if known, and the exact action or answer needed.
4. **How to reproduce / use** — Use “How to reproduce” for a failure and “How to use” for a feature or workflow. Include the shortest usable sequence, its prerequisites, and the expected result. Omit it when nothing is repeatable or runnable. A next step that needs the procedure refers to this section without repeating it.

## Keep it readable

- Use sentence case, short paragraphs, and flat lists. Cut preambles, praise, and repeated facts. Use tables only for comparable values.
- Link the file and line, PR, issue, artifact, or primary source beside the claim it supports, with descriptive labels and verified destinations. Cite external claims when sources exist. Distinguish confirmed results, reported observations, and unverified expectations.
- Use inline code for identifiers and short commands, and fenced, language-tagged blocks for copyable commands, code, or payloads. Keep console output and explanations outside command blocks. Label commands as run or proposed when it matters.
- Put long logs in a labeled `<details>` block when the client supports collapsible Markdown; otherwise link them or quote a short excerpt. Keep the TLDR and essential instructions visible.

Before sending, check that the first sentence answers the request, the next steps are real, and each blocker names the needed input.
