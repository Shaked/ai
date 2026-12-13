# Resolver and server function

SQL: `<skill dir>/../../reference/schema.sql` (tables, `resolve`). Port it; there is no shared library.

```
resolve(flag, account):
  default = flag.values[0]
  if flag.audience == none: return default
  covered = flag.audience == all or (flag.audience == admin and account.is_admin)
  if override(flag, account) exists: return it
  if flag.chooser == user and covered and choice(flag, account) is choosable: return it
  if covered: return flag.value
  return default

change(actor, flag, field, account, new):   # every surface calls this, never the tables
  value, audience, override: require actor.is_admin
  choice: require actor == account, flag.chooser == user, new choosable
  require new in flag.values, or in {none, admin, all} for audience
  in one transaction: write it, append (now in UTC ISO-8601, actor, flag, account, field, old, new) to flag_log; new = null deletes an override (admin) or the actor's own choice
```

`fixtures/conformance.json` holds `accounts`, `flags`, `overrides`, `choices` and `cases`. Load the first four, then check each case `[flag, account, expected]`.
Never edit a shared row to make a resolver pass.
