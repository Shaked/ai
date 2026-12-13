---
name: templated-responses
description: >
  Owner replies: what to do first, then at most three checked lines, then details behind a link.
---

# Templated responses

Finish the work first. A format the user requires wins.

## Shape

1. **What you need to do**: numbered steps, each item named in words and linked. Or only `Nothing needed from you.`
2. **What happened**: at most three lines, each ending in `checked` or `not checked`.
3. **Details**: one link, or a `<details>` block for logs and commands in language-tagged fences.

## Wording

- Read pstack's `ketchup`, `unslop` and `technical-writing` SKILL.md files and follow them. This skill wins where
  they differ: name an item `#12 (tool text wording)`.
- A question to the owner says what is decided, each option by what it does, your recommendation, what happens if
  nobody answers, and where to answer. Never name options by letters only.
- Never write `unchanged` or `still open` alone: say the item, its state, and what happens next.
- Read pstack's `principle-never-block-on-the-human` SKILL.md and follow it for reversible work. Ask the owner
  only about money, secrets, deleting data, or a decision no agent can make.

Only GitHub comments end with the Claude Code footer.

Before sending, run `python3 <skill dir>/scripts/reply_lint.py < reply.md` from the host root; fix each line it prints. `<skill dir>` is this file's folder.
Required on Codex; add `--surface telegram` or `github` for those posts.
