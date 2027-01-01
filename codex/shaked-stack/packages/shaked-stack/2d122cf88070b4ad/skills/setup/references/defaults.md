# Shared defaults

The owner's definitions repository holds `defaults.json`: what every repository gets.
A host leaves a default out only in its exceptions file, which `defaults.json` names, with a reason.

Ask the owner for the definitions repository once if the host's `AGENTS.md` does not name it. In the host checkout:

```sh
gh api repos/<definitions repo>/contents/defaults.json -H 'Accept: application/vnd.github.raw' > "$TMPDIR/defaults.json"
gh api repos/<host repo> > "$TMPDIR/repo.json"
python3 -I '<skill dir>/scripts/defaults.py' check --defaults "$TMPDIR/defaults.json" --repo-json "$TMPDIR/repo.json"
```

It only reads. One line per finding:

- `ok <id>`, `skip <id>: <why>` (does not apply), `except <id>: <reason>`: nothing to do.
- `missing <id>: <what>`: add it without asking, with the stack step that owns it
  ([telegram.md](telegram.md), [init.md](init.md), [labels.md](labels.md); the `observability` skill). A workflow line is a plain edit.
  A repository setting: run the command the definitions give; if GitHub refuses, list it for the owner.
- `manual <id>: <sentence>`: no script can read it. Look yourself.
- `ERR:defaults <problem>`: fix the named file first.

Never write the exceptions file without the owner's yes in this session for that default; date the reason.
Never copy a skill, script or template from another repository to pass: install it from its home, pinned.
Report the `missing` lines fixed, those left, and the `manual` lines.
