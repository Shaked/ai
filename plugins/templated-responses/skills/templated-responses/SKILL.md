---
name: templated-responses
description: "Owner replies: answer first in plain prose, steps only when the owner must act, details behind a link.\n"
---

# Templated responses

Finish the work first. A format the user requires wins.

## Chat

- Answer first, in plain prose.
- Owner has a step: a line `What you need to do`, then numbered steps naming each item in words.
  No step: write nothing about it; `Nothing needed from you.` fails the lint.
- No HTML: chat shows `<details>` as text. Details: one markdown link, or none.
- Say in words what you did not verify. No `checked` labels.
- A status question gets at most 60 words. No internal ids.
- Offer to do a thing only after trying it or its dry run this turn.

## Posts (GitHub, Telegram)

The chat rules, plus a linted shape: `What you need to do` first, each step linked; at most three lines of what
happened, 120 words; items named `#12 (tool text wording)`; details as one link, a GitHub `<details>` block or a
Telegram `<blockquote expandable>`. Only GitHub comments end with the Claude Code footer. The hook checks only GitHub
comments that open with that heading or mention the owner.

Read pstack's `ketchup`, `unslop` and `technical-writing` SKILL.md files and follow them.

## Questions

Read pstack's `principle-never-block-on-the-human` SKILL.md and follow it for reversible work. Ask the owner only
about money, secrets, deleting data, or an intent no agent can know; the consult role answers the rest, and the
reply says what it decided.

- Use the question tool: one question per call, each standing alone: what is decided, what each option does
  (recommended first, never letters only), what happens if nobody answers.
- Visible or numeric choice (layout, wording, threshold, chart): Claude Code attaches a preview to each option (mock-up,
  before and after, exact text); a link to a small private interactive page goes in the first line when the owner must
  play with it. Codex and ChatGPT: the client's interactive view, else previews as text. A known yes or no needs none.
- No question tool (assistant agent, GitHub, Telegram): one question per message, first line, options below as a
  list, where to answer, nothing else. Other posts hold no question (`question-in-body`).

Before sending, run `python3 <skill dir>/scripts/reply_lint.py < reply.md` from the host root and fix each line it prints.
Required on Codex. Add `--surface telegram`, `github` or `ask` (a Codex question) for those posts.
