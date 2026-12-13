---
name: templated-responses
description: >
  Owner replies: what to do first, at most three checked lines, details behind a link.
---

# Templated responses

Finish the work first. A format the user requires wins.

## Shape

1. **What you need to do**: numbered steps, each item named in words and linked. Or only `Nothing needed from you.`
2. **What happened**: at most three lines, each ending in `checked` or `not checked`.
3. **Details**: one link, or a `<details>` block for logs and commands in language-tagged fences.

## Wording

- Read pstack's `ketchup`, `unslop` and `technical-writing` SKILL.md and follow them. This skill wins where
  they differ: name an item `#12 (tool text wording)`.
- A question to the owner says what is decided, what each option does, your recommendation, what happens if
  nobody answers, where to answer. Never name options by letters only.
- Never write `unchanged` or `still open` alone: give the item, state and next step.
- Read pstack's `principle-never-block-on-the-human` SKILL.md and follow it. Ask the owner
  only about money, secrets, deleting data, or a decision no agent can make.

Only GitHub comments end with the Claude Code footer.

Before sending, run `python3 <skill dir>/scripts/reply_lint.py < reply.md` from the host root, with `--surface telegram` or
`github` for those posts; fix each line. Required on Codex. Claude Code's hook does this at turn end and before posts.
Off: `reply.hook` false.
