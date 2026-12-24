---
name: closed-loop
description: >
  Close the loop on a feature: one check that goes the way its user goes, reads what its user reads, and compares that with
  what the system answered. Use before calling a feature done or working, when the owner found a bug by hand, or when a
  feature calls an outside service that the tests replace with a stand-in.
---

# Skill: Close the loop from one end to the other

A feature is done when a check has gone the whole way its user goes, and what the user reads at the end agrees with what
the system answered. "The tests pass" says less than that when the tests stop before the screen, or stand in for a service.

## Rules
- No person in the loop. A step that needs the owner to look is a missing check: write it.
- Never report "works" for a path that no check walked. Say which of the three kinds below covered it.
- The owner finds a bug by hand: first add the check that fails on it, then fix it. The fix is done when that check passes.
- Never weaken, skip or retry a check to make it pass.

## Steps
1. **Name the loop.** Where the user starts (a page, a chat, a command, a tool call of an AI app), each part the request
   passes (client, API, storage, outside service), and what the user reads at the end.
2. **Hold one end to the other.** The check reads the system's answer from the API or the store, works out by itself what the
   user should see, and holds the screen or the reply to it. Never reuse the product's own function for that: a wrong
   summary would agree with itself.
3. **Cover every kind of answer.** List what each part can answer: yes, no, not sure, part of an answer, nothing, an
   error, an old answer. The stand-in must be able to give each one, and the check asserts what the user sees for each.
4. **Stand-in run, on every pull request.** The real client or a browser, the real server, stand-ins only for outside
   services and people. Free, no key. The `contract-tests` skill has the method for clients and sign-in.
5. **Real run, with nothing stood in.** At least one check per feature where the real outside service answers:
   - the key comes from the owner's vault, on the main branch only, never on a pull request;
   - it starts after a merge that touches the feature, on a schedule (the service changes without us), and by hand;
   - it sends only text of ours, never a user's, and logs results, never the text;
   - it costs little: a fixed, small number of requests, no retry, a limit in the code;
   - it asserts what must always hold (an answer came, in time, in the right shape, and the user sees that answer),
     and prints what the service said without asserting its opinion.
6. **Reach the deployed app where you can.** The real run is best against the deployed app with an account of its own. When the
   account cannot reach the feature there (a flag, a role), run it against the same code started in the job, and write
   down that the deployment's own settings are not covered.
7. **Write the page.** The host keeps `docs/operations/closed-loop.md`: one row per feature, with the columns
   Stand-in, Real and Not verified. Each cell names the check and when it runs, or the reason there is none.
   A new feature adds its row in the same pull request.
8. **Report.** For each loop: stand-in run passed, real run passed (with its link), or not verified and why.
   Until the real run has passed, write "checked with stand-ins only".
