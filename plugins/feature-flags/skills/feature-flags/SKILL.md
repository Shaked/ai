---
name: feature-flags
description: >-
  Put new behaviour behind a flag with named values (colours, sides, on or off),
  set by audience or chosen by each user. Use when planning or reviewing a
  feature, a visible change or a risky change, and when removing old flags.
---

# Feature flags

One contract; each project implements it in its own language. `<skill dir>` is this file's directory.

## The model

A flag has:
- `name` and a one-line `meaning`.
- `values`: two or more named values in order (`off, on`; `right, left`; `purple, orange, green`). The first is the default.
- `audience`: `none`, `admin` or `all`. A new flag ships at `admin`, or at `all` only when the task says so.
- `value`: what the audience gets.
- `chooser`: `admin` (only an admin sets it) or `user` (each user picks from `values` or a subset the flag names).
- Optionally, an admin override per account.

An account gets the first that applies:
1. Audience `none`: the default, for everyone. This is the off switch.
2. The admin override for that account.
3. The user's own choice, when `chooser` is `user` and the audience covers the user.
4. The flag's `value`, when the audience covers the account.
5. The default.

## When to add a flag

New behaviour, a visible change or anything risky; not a bug fix. A plan adding behaviour names its flag or says why it has none.

## Surfaces

Each project provides these, every action calling one server function:
- Admin: list flags with meaning, values and audience; set value, audience and per-account override.
  A web page or a bot menu with buttons, plus API and MCP tools.
- User: for `chooser: user` flags, a settings entry or bot menu to pick a value.
- Every change is recorded (who, when, from, to); accounts per value is a metric the owner can read.

Only an admin changes a value, audience or override; a user changes only their own choice.

## Remove a flag

Flags are not permanent. The audit lists a flag at audience `all` with one value for 30 days as "remove the flag, keep the behaviour".

## Resolver

Schema, resolver and server function: [references/resolver.md](references/resolver.md).
Run every row of `<skill dir>/../../fixtures/conformance.json` in your tests; a resolver passes when it matches all.

TODO: percent rollouts, experiments and remote flag services.
