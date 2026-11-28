---
description: Run two independent read-only reviews of the requested scope.
argument-hint: "[scope]"
disable-model-invocation: true
---

Delegate to `/review:consensus` and forward $ARGUMENTS. If the host cannot invoke that skill by name, read `skills/consensus/SKILL.md` inside this plugin. If no scope is supplied, review the current changes. Leave files untouched.
