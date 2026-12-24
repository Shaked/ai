# Shared defaults

The owner keeps one list of what every repository gets, `defaults.json`, in a definitions repository.
A host leaves a default out only in its own exceptions file, which `defaults.json` names, with a reason.

Ask the owner for the definitions repository once if the host's `AGENTS.md` does not name it. Then, in the host checkout:

```sh
gh api repos/<definitions repo>/contents/defaults.json -H 'Accept: application/vnd.github.raw' > "$TMPDIR/defaults.json"
gh api repos/<host repo> > "$TMPDIR/repo.json"
python3 -I '<skill dir>/scripts/defaults.py' check --defaults "$TMPDIR/defaults.json" --repo-json "$TMPDIR/repo.json"
```

It reads only, and prints one line per finding:

- `ok <id>`: nothing to do.
- `missing <id>: <what>`: add it, without asking, with the stack step that owns it
  (Telegram: [telegram.md](telegram.md); stack files: [init.md](init.md); labels: [labels.md](labels.md)).
  A workflow line is a plain edit. A repository setting: run the command the definitions give for it; if GitHub refuses, list it for the owner.
- `manual <id>: <sentence>`: no script can read it. Look yourself, and report what you could not check.
- `skip <id>: <why>`: the default does not apply here.
- `except <id>: <reason>`: the host left it out.
- `ERR:defaults <problem>`: fix the named file first.

Never write or change the exceptions file without the owner's yes in this session for that default; put the date in the reason.
Never copy a skill, script or template from another repository to make a line pass: install it from its home, pinned.
Report the `missing` lines you fixed, the ones left, and the `manual` lines, one line each.
