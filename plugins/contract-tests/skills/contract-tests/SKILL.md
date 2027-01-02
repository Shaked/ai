---
name: contract-tests
description: >
  End-to-end contract tests without real clients, people or model calls. Keep the server real, replace each human or binary
  step with a mock that speaks the protocol, discover endpoints, one profile per client, and prove atomic and idempotent writes.
---

# Skill: End-to-end contract tests without real clients or model calls

Use to prove a client connects end to end or to automate sign-in, consent and other manual client checks.

## Rules
- Use `shaked-stack:useful-tests` (standalone `layers:useful-tests`) when available.
  Assert the client's contract and side effects. Prove each case reaches the intended path.
- Tests run in ordinary continuous integration and on a developer's machine with the project's unit command.
  No person, no client binary, no browser sign-in, no paid model call.
- No manual checks. If a step needs a human, the design is wrong: redesign it (step 2).
- Writes must be atomic and idempotent, and the tests must prove both.

## Host values
Helper names, paths and owner rules come from the host's own short skill, which links to this one.
Same on Claude Code and Codex; no step differs.

## Steps
1. **Write the contract down first.** List each wire exchange the real client makes: request method, path, headers and body;
   response status, headers and body. Take it from the protocol's specification and the client's published documentation.
   Write "not checked" for anything you did not read.
2. **Replace every human or binary step with a mock that speaks the protocol.**
   - Sign-in and consent: a session cookie from the helpers, plus a scripted POST of the consent form.
   - The client: a scripted client that follows the specification, or the official SDK client with its `fetch` pointed
     at the in-process router.
   - Outbound fetches (client metadata documents, images): spy on the global `fetch` and stub the resolver.
   - Blob or object storage: mock the module.
3. **Keep the server real.** Call the router in-process against an in-memory or embedded database.
   Never mock a request handler, a token check or a query.
4. **The client discovers, it never assumes.** Follow the discovery chain the protocol defines (for example: the challenge
   header, then the resource metadata, then the authorization server metadata) and use only the endpoints the documents list.
   Assert what clients depend on: the issuer; the code challenge method (S256 only, if others are offered);
   the authentication method (`none` for a public client); the registration endpoint; whether the client identifies itself
   by a metadata document rather than registering; `state` and `iss` on the redirect; the exact loopback port;
   token fields and `cache-control: no-store`; the protocol's error body shape and the transport's error codes;
   and token rotation (replaying an old refresh token gets the invalid-grant error and revokes the grant,
   so the new access token is refused with the unauthorized status).
5. **One profile per client.** Use a table of identity, redirect URI, whether the resource parameter is sent and protocol
   version, then `describe.each` over it. When a real client fails in the field, add its profile first, then fix the server.
6. **Fail on hidden spend.** A fetch guard fails on any host other than the server under check and the mocked URLs.
7. **Prove atomicity and idempotency for each write.**
   - Inject a database failure: throw on the write statement, and separately instead of the commit.
     Assert the stored row is byte-equal to before, and that one retry succeeds.
   - Replay the same request: same status and body, and one write (a version or update time changes once).
   - Concurrency: run two writes with `Promise.all`; neither is lost.
   - Conflict: a stale precondition gets 412 (or the protocol's equivalent) and no write.
8. **Run.** Put the tests where the project's unit command finds them. A new file starts with the environment comment
   the runner needs. Never skip, disable or weaken an existing assertion. A deliberate behaviour change edits only that
   assertion and is named in the pull request body.
9. **Report.** List each contract item as passed, failing (with the gap at file and line) or not checked
   (with what would check it). Never write "verified with a real client".
