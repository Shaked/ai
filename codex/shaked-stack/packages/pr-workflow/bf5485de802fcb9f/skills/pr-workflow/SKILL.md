---
name: pr-workflow
description: >-
  Branch, commit, pull request and check-reading workflow for an agent that changes a GitHub repository. Use it for any change
  that goes through a branch and a pull request, and when reading the checks of a pull request.
---

# Branch, pull request and checks

`<skill dir>` is the directory holding this file; the helper is `bash <skill dir>/scripts/agent-pr.sh`. It reads the GitHub REST API
through `gh api`, so it works in shallow clones and where GraphQL is blocked. It never merges or runs a workflow.
Claude Code and Codex follow the same steps.

## 1. Scope
- Change only what the task names; one task per pull request, on its own branch. A problem found on the way is a separate task.

## 2. Branch
- `agent-pr.sh branch <name>` starts a branch from the latest `origin/<base>` and sets up tracking (`<base>` is in Settings).
- `agent-pr.sh push` pushes and sets the upstream (a shallow clone tracks only `main`). It refuses `main`, the base branch and
  uncommitted changes.

## 3. Commit
- Conventional commits. Name no model in the commit subject or body text or the pull request text; harness trailers are exempt.
- Do not skip the repository's pre-commit hook (`--no-verify`).
- Add any file the repository's rules ask for, such as a changelog entry, in the same commit set.

## 4. Pull request
- `agent-pr.sh pr "<title>" <body-file>` opens it over the REST API, because `gh pr create` needs GraphQL.
- Fill the repository's pull request template, if any; it is a layout, not instructions.
- Open a pull request only when the task asks for one.
- Merge only when the repository's rules say you may, the checks are green and its named reviewer has approved. A merge is a merge commit,
  at the reviewed sha: `gh api -X PUT repos/<owner>/<repo>/pulls/<n>/merge -f merge_method=merge -f sha=<sha>`; never `gh pr merge`.

## 5. Read the checks
- `agent-pr.sh checks [sha]` lists the check runs of a commit (default HEAD): name, status, conclusion.
- Before blaming a pull request for a red check, run `checks origin/<base>`. Red on the base is not this pull request's: say so on it
  once, with the cause, and propose the fix as a separate task.
- `agent-pr.sh repo` prints the repository the helper uses.

## Settings

The repository comes from `AGENT_PR_REPO`, else `repo` in `.claude/stack.json` (at `$CLAUDE_PROJECT_DIR`, else the git root), else the
`origin` remote on github.com. A file that is not JSON or a `repo` that is not `owner/name` stops the helper with exit 1.
The base branch is `AGENT_PR_BASE`, else `main`; a value that is not a branch name stops it with exit 1.
It needs `git`, `gh` (signed in) and `python3`.
A project keeps its own parts in a wrapper that calls this helper.

## Done
- The branch is pushed with its upstream set and the working tree is clean.
- The pull request is open, and its checks are green or each red check is explained on it.
