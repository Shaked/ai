Keep skills simple. Use a single `SKILL.md` for short skills.

Keep plugins under `plugins/` and register each in both marketplaces. Add an eval suite for every skill and command under `evals/<plugin>/<skills|commands>/<name>.json`. Run `python3 evals/run.py --check` before opening a PR.

Keep skills short: at most 80 lines and 700 words per `SKILL.md`, with smaller limits for commands, references, templates and agents. No model ids or secrets under `plugins/`.
The limits live in `evals/test_skill_budget.py`; files over a limit are listed in `evals/budget-allow.json`, which may only shrink.

Never push a tag: merge the version; the workflow tags it; read it back. `.github/workflows/plugin-tags.yml` runs `scripts/plugin-tags.py`.
