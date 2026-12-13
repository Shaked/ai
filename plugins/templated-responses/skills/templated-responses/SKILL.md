---
name: templated-responses
description: >
  Owner replies: what to do first, then at most three checked lines, then details behind a link.
---

# Templated responses

Finish the work first. A format the user requires wins.

## Shape

1. **What you need to do**: numbered steps, each item named in words and linked. Or only `Nothing needed from you.`
2. **What happened**: at most three lines, each ending in `checked` or `not checked` (never for work in progress).
3. **Details**: one link, or a `<details>` block for logs and commands in language-tagged fences.

## Wording

- Read pstack's `ketchup`, `unslop` and `technical-writing` SKILL.md files and follow them. This skill wins where
  they differ: name an item `#12 (tool text wording)`.
- Never write `unchanged` or `still open` alone: say the item, its state, and what happens next.
- A status question gets at most 60 words, the answer first. No internal ids.

## Questions

A reply holds no question (lint rule `question-in-body`). Read pstack's `principle-never-block-on-the-human`
SKILL.md and follow it for reversible work. Ask the owner only about money, secrets, deleting data, or an intent no agent can know; the
consult role answers the rest, and the reply says what it decided.

- Use the question tool (where the host has `question-hook.mjs`, it lints each call; fix what it reports): one question
  per call, each standing alone: what is decided, what each option does (recommended first, never letters only), what
  happens if nobody answers.
- Visible or numeric choice (layout, wording, threshold, chart): Claude Code attaches a preview to each option (mock-up,
  before and after, exact text); a link to a small private interactive page goes in the first line when the owner must
  play with it. Codex and ChatGPT: the client's interactive view, else previews as text. A known yes or no needs none.
- No question tool (assistant agent, GitHub, Telegram): one question per message, first line, options below as a
  list, where to answer, nothing else.

Only GitHub comments end with the Claude Code footer.

Before sending, run `python3 <skill dir>/scripts/reply_lint.py < reply.md` from the host root (`<skill dir>` is this
file's folder) and fix each line it prints. Required on Codex, with `--previous <last reply>`.
Add `--surface telegram`, `github` or `ask` (a Codex question) for those posts.
