---
name: observability
description: Plan and verify signals that people and agents use to understand product, code, or infrastructure changes. Covers metrics, logs, traces, product events, AI tokens, and cost.
---

# Observability

If the change only fixes wording, stop here. At the start of a change, decide how people and agents will recognize success, spot trouble early, and diagnose failure. Reuse existing signals. Add only what you need to answer an open question about the change.

- Use metrics for counts, success and failure rates, and duration. Track backlog or resource use when it can signal trouble early.
- Use logs with named fields for failures and key state changes. Include the error type when available.
- Use traces to follow work across services or queues and find the slow or failed step.
- Use events for product outcomes such as signup completion. Record the event when the outcome occurs. If the same outcome can be reported twice, repeat the attempt. Make sure that the destination records one event for that outcome.

Use stable names and timestamps. Carry a shared request, job, or trace ID across related logs, traces, and events. Keep those IDs out of metric labels.

For model calls, record the provider, model, operation, and reported input and output tokens per attempt, including retries. Keep the provider's cache breakdown and count each token once. Use reported cost when available. If cost is missing and you have usage and rates, report an estimate. Include the currency. Record the agent run's token and cost totals when available. Treat missing values as unknown.

Keep secrets, personal data, and raw model prompts and responses out of telemetry.

Document where authorized agents can query the signals and what the key fields mean. Run or replay a successful case and a relevant failure. Use the agent's permissions to find and connect both sets of records. If access is missing, document what the agent needs and how to check both cases once it has access.
