Requires the stack and its required skills.

- Keep plugins under `plugins/`; register each in both marketplaces.
- Every skill and command has an eval suite: `evals/<plugin>/<skills|commands>/<name>.json`.
- Before a PR: `python3 evals/run.py --check`.
- Keep skills simple and short: a short skill is one `SKILL.md`, at most 80 lines and 700 words. `evals/test_skill_budget.py` holds every limit; `evals/budget-allow.json` lists files over one and may only shrink.
- No model ids or secrets under `plugins/`.
- Never push a tag: merge the version; the workflow tags it; read it back. `.github/workflows/plugin-tags.yml` runs `scripts/plugin-tags.py`.
