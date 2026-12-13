---
name: templated-responses
description: >
  Owner replies: what to do first, at most three checked lines, then details behind a link. Use for every owner reply.
---

# Templated responses

Finish the work first. A format the user requires wins.

## Shape

1. **What you need to do**: numbered steps, each item named in words and linked. Or only `Nothing needed from you.`
2. **What happened**: at most three lines, each ending in `checked` or `not checked`.
3. **Details**: one link, or a `<details>` block for logs and commands.

## Wording

- Read pstack's `ketchup` SKILL.md and follow it to list what waits for the owner.
- Read pstack's `unslop` and `technical-writing` SKILL.md files and follow them. This skill wins where they
  differ: name an item `#12 (tool text wording)`.
- For reversible work, read pstack's `principle-never-block-on-the-human` SKILL.md and follow it. Ask the
  owner only about money, secrets, deleting data, or a decision no agent can make.

Before sending, run `python3 <skill folder>/scripts/reply_lint.py < reply.md` from the host repository and fix each line it prints.
