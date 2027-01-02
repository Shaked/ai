---
name: side-by-side
description: >
  Run two or more implementations of one part through the same input and expected output files, and read the
  differences in one table. Use for a migration, such as SQLite to a managed database, a change of provider, or a
  rewrite that must behave the same as the code it replaces.
---

# Skill: Run implementations side by side

A part that is already real gets a new implementation: SQLite becomes Postgres, one provider replaces another, a
rewrite replaces old code. Run every implementation through the same cases, so that each difference shows before
the switch.

A **variant** is a named choice of implementation for each part, such as `memory`, `sqlite` or `postgres`.
Parts, fakes, cases and layers mean what the `layers` skill of this plugin says.

## Rules
- Use `useful-tests` to choose observations. Check that each case exercises the intended variant and its failure modes.
- A variant is right when its output equals `.out`. Two variants that agree with each other can be wrong together.
- Any number of variants can run. The fake is always one of them.
- Hold two things to the case: what the user reads, and what the part stored. Dump the stored state in one fixed
  form: sorted keys, one row per line.
- Variants may differ only where a list says so. The host keeps `tests/layers/differences.md`: one line per allowed
  difference with its reason, such as the format of an id. The runner hides only those. Any other difference fails.
- Never loosen a `.out` so that a new variant passes.

## Steps
1. **Name the part and its variants.** Keep one table, `tests/layers/variants.json`: each variant name, and the
   implementation it gives each part.
2. **Put the choice behind the interface of the part.** One setting picks the variant. No caller branches on it.
3. **Run every case through every variant.** Print one table: a row per case, a column per variant, and in each cell
   "same" or the first line that differs.
4. **Add the cases the new variant can fail.** Read its limits and write a case for each one the path can reach: the
   largest item, the page size, the order of a list, a read right after a write, two writes at once, each kind of
   error. A new case passes on the variant in use first. If it cannot, the plan has a gap.
5. **Sort each difference.**
   - The variant has a bug. Fix the variant.
   - The difference is allowed. Add its line to `differences.md`.
   - The plan never decided, for example the order of a list. Decide in the plan, then go back to layer 0 as the
     `layers` skill says.
6. **Replay real input when there is some.** Record real requests, remove personal data and secrets, and add them as
   cases. Or send the new variant a copy of each live request and hold its answer to the answer of the variant in
   use. The user never sees the answer of the new variant. A run that spends, or that writes to a production
   account, waits for the owner's yes.
7. **Switch with one setting.** Switch when every cell says "same" for the time the plan sets. The old variant
   stays for one release as the way back. Then remove it. The fake stays.
8. **Report.** Post the table, and add the row to `docs/layers.md`: the variants, the cases, and what the run found.
