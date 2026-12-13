# Model rule

Skills name roles only. Run check first; create `.claude/rules/` if missing.

```sh
python3 -I '<skill dir>/scripts/stack-config.py' render-rule > .claude/rules/stack-models.md
```

Codex: add `--runtime codex` and write `.agents/stack-models.md` (create `.agents/` if missing).
