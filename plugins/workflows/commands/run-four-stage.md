---
description: Run the four-stage workflow for a requested change.
argument-hint: "[scope]"
disable-model-invocation: true
---

Delegate to `/workflows:four-stage` and forward $ARGUMENTS. If the host cannot invoke that skill by name, read `skills/four-stage/SKILL.md` inside this plugin. If no scope is supplied, use the user's request and current changes.
