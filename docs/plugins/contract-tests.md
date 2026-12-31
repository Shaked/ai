# Contract Tests

[Contract Tests](../../plugins/contract-tests/skills/contract-tests/SKILL.md) is a method for end-to-end contract tests of a server and the clients that talk to it, run with no person, no client binary, no browser sign-in and no paid model call. It keeps the server real, mocks each human or binary step with a protocol speaker, follows discovery, uses one profile per client, fails on hidden spend and proves each write atomic and idempotent. It ships text only, no scripts. Helper names and paths come from the host's own short skill, which links to this one. It reads the same on Claude Code and on Codex.

[Closed Loop](../../plugins/contract-tests/skills/closed-loop/SKILL.md), in the same plugin, says when a feature is done: one check goes the way its user goes and compares what the user reads with what the system answered. Stand-ins run on every pull request, and one run with the real outside service runs on the main branch, after merges, on a schedule and by hand.

**Claude Code**

```sh
claude plugin marketplace add Shaked/ai
claude plugin install contract-tests@shaked-plugins
```

**Codex**

```sh
codex plugin marketplace add Shaked/ai
codex plugin add contract-tests@shaked-plugins
```
