---
name: consensus
description: Run two independent read-only reviews when the user requests this consensus workflow.
---

# Consensus Review

Use this workflow when the user requests it. Keep the review read-only. If no scope is given, review the current changes.

Set one fixed scope, revision, and diff for both reviewers. Include in-scope untracked files. Reuse relevant available review skills and the repository's review guidance. Give two independent read-only reviewers the same evidence and guidance. Ask each to challenge a different aspect of the change, such as correctness or compatibility. Keep further delegation with the coordinator.

Collect each reviewer's evidence and findings before sharing one review with the other. Then do one bounded reconciliation against the shared evidence. Keep each distinct supported finding. Keep material dissent unresolved when evidence does not resolve it. Do not force approval, use a vote, or delegate further reviewers.

If two independent reviewers are unavailable, report that review was limited and name the unavailable part. Do not present a single review pass as independent review.

Report the revision and diff scope, each finding with evidence and location, the reconciliation result, unresolved material dissent, and any limit on independence.
