# Decision APIs

A decision API returns a typed choice or score for a bounded question. Keep the procedure in the skill and use only a route already configured and approved for this runtime.

## TypeSafe Jev Choice

Jev returns labeled choices with probabilities. Use it for a narrow semantic question. Prefer a configured Jev route unless the user selects another provider. The local `jev` command can show the request shape without sending it:

```sh
jev --provider typesafe --dry-run classify 'Claim: the invoice total is incorrect. Evidence: the line items sum to $42.00, but the printed total is $47.00.' --labels 'supported,contradicted,unclear' --instructions 'Does the evidence support the claim that the invoice total is incorrect?'
```

This dry run is a smoke check only. Use the matching route that is already approved and configured. Do not add a key or change provider setup. Read the [TypeSafe Choice reference](https://docs.typesafe.ai/primitives/choice.md).

## OpenAI Decisions API

Use the [OpenAI Decisions API](https://developers.openai.com/api/docs/guides/decisions) only when this runtime exposes an approved route. Send a small state and a bounded choice question. Treat uncertainty or an invalid result as no decision.

## Google Gemini Decisions API

Use the [Google Gemini Decisions API](https://aistudio.google.com/docs/decisions-api) only when this runtime exposes an approved route. Keep the question bounded and the submitted evidence minimal.

## Anthropic Structured Outputs

[Anthropic Structured Outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs) constrain a response to a schema. Use them as an explicit schema-based fallback when a decision API is unavailable and the host has an approved configured route. A schema does not establish that a judgment is correct.

## OpenRouter Decisions API

OpenRouter exposes Jev through its [Decisions API](https://openrouter.ai/docs/api/api-reference/alphadecisions/submit-a-decisions-request). Use it only through a route already approved and configured in this runtime. The Jev CLI supports an explicit `openrouter` provider when that route is the configured approved route.
