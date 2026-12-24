---
name: closed-loop
description: >
  Close the loop on a feature: one check that goes the way its user goes, reads what its user reads, and holds that to
  what the system answered. Use before calling a feature done or working, when the owner found a bug by hand, or when a
  feature calls an outside service that the checks replace with a stand-in.
---

# Skill: Close the loop from one end to the other

A feature is done when a check has gone the whole way its user goes, and what the user reads at the end agrees with what
the system answered. Each loop is covered in one of three ways: a **stand-in run**, a **real run**, or **not verified**.

## Rules
- No person in the loop. A step that needs the owner to look is a missing check: write it.
- Never report "works" for a path that no check walked. Say which of the three covered it.
- The owner finds a bug by hand: first add the check that fails on it, then fix it.
- Never weaken, skip or retry a check to make it pass.
- A new key, a paid call or a scheduled job that spends needs the owner's yes first, with the cost for a month.
  Until then the loop is not verified.

## Steps
1. **Name the loop.** Where the user starts (a page, a chat, a command, a tool call of an AI app), each part the request
   passes, and what the user reads at the end.
2. **Hold one end to the other.** The check reads the system's answer from the API or the store, works out by itself what
   the user should see, and holds the screen or the reply to it. Never reuse the product's own function for that: a wrong
   summary would agree with itself.
3. **Cover every kind of answer.** List what each part can answer: yes, no, not sure, part of an answer, nothing, an
   error, an old answer. The stand-in can give each one, and the check asserts what the user sees for each.
4. **Stand-in run, on every pull request.** Our own screen in a browser with a session made for the run, and the real
   server. Someone else's client, such as an AI app, is a scripted client, as the `contract-tests` skill says.
   Stand-ins only for outside services and people. Free, no key.
5. **Real run, where the real outside service answers.** A workflow of its own, never part of the unit command:
   - the key comes from the owner's vault, and the settings of the pipeline limit it to the main branch;
   - it starts after a merge that touches the feature, on a schedule (the service changes without us), and by hand;
   - it sends only text of ours, and prints the service's result, never text;
   - a fixed, small number of requests, and a limit in the code;
   - it asserts what must always hold: an answer came, in time, in the right shape, and the user sees that answer.
     It does not assert the service's opinion.
   - A call with an effect (a payment, a message, a stored row) uses the service's own sandbox or an account and a
     recipient of ours, and removes what it made. No safe way: not verified.
   - No outside service in the loop: this step does not apply. The page says "none needed", and the stand-in run is
     the whole loop.
6. **Reach the deployed app where you can.** The real run is best against the deployed app with an account of its own.
   When that account cannot reach the feature there, run the same code in the job, and write down that the
   deployment's own settings are not covered.
7. **Write the page.** The host keeps `docs/operations/closed-loop.md`: one row per feature, with the columns
   Stand-in, Real and Not verified. Each cell names the check and when it runs, or the reason there is none.
   A new feature adds its row in the same pull request.
8. **Report.** Merge on the stand-in run, then read the first real run and report it with its link. Until it has
   passed, write "checked with stand-ins only". A red real run goes to the owner as a failure, and its row is
   not verified until it is green again.
