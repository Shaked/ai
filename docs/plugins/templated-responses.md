# Templated Responses

[Templated Responses](../../plugins/templated-responses/skills/templated-responses/SKILL.md) makes owner replies plain: the answer first in prose, a `What you need to do` section with numbered steps only when the owner has a step, and details behind one link. A reply with no step says nothing about it: the line `Nothing needed from you.` fails the lint on every surface.

Owner questions go through the question tool, one at a time, with previews for visible or numeric choices.

## What the lint checks

`scripts/reply_lint.py` checks a reply.

- **In chat** it blocks only a few near-certain mistakes, because a blocked reply is shown twice: that retired line, `<details>` or `<summary>` tags (chat shows them as text), the heading without numbered steps, internal ids, a checks claim without its link, and a status answer over 60 words.
- **GitHub comments and Telegram messages** also keep a shape: the heading first with linked steps, at most three lines of what happened, 120 words, items named in words, no question except a lone one, and details in a GitHub `<details>` block or a Telegram `<blockquote expandable>`.

## Where the lint runs

- On Claude Code an end-of-turn hook runs the lint by default. Set `reply.hook` to false in `.claude/stack.json` to turn it off.
- The hook also checks Telegram MCP text (`notify.py` keeps its own templates), and GitHub comments posted with `gh api` or an MCP tool that open with the heading or mention the owner.
- The hook does not check `gh issue comment` and `gh pr comment`, or a comment with no step and no mention, such as a dispatcher handoff. Lint those with the script.
- The Stop hook also fires in machine-facing child sessions, where a last line `PUSHED <sha> PR <n>` or `BLOCKED <reason>` skips the check.
- A reply the owner asked for as JSON, CSV or TSV passes when it is only that format.
- Codex has no hook, so the skill makes the lint a required step.

## Install from this checkout

Add the local marketplace and install the plugin.

**Codex**

```sh
codex plugin marketplace add .
codex plugin add templated-responses@shaked-plugins
```

Example prompt: `$templated-responses Summarize this fix and show me how to verify it.`

**Claude Code**

```sh
claude plugin marketplace add .
claude plugin install templated-responses@shaked-plugins
```

Run `/templated-responses:templated-responses` with your request.
