# Coding in layers

Use [layers](skills/layers/SKILL.md) to build a feature with fakes first, then make one part real at a time.
Use [useful-tests](skills/useful-tests/SKILL.md) to decide what each case should check and
[side-by-side](skills/side-by-side/SKILL.md) to run different implementations against the same cases.
The animation is a recording of [the interactive page](page/index.html).

<img src="page/layers-light.gif" width="920" alt="Animation: layer 0 fills step by step as one lane of fakes. Each later layer starts beside it with one more real part and is compared with the lane on its left. Three workflows grow side by side, and at the end every lane matches.">

| In the animation | Meaning |
| --- | --- |
| Dashed empty circle | A fake part, such as a folder on disk in place of the bucket. |
| Filled purple circle | A real part. |
| Filled purple circle with a ring | The part that became real in this layer. |
| Green `=` | The step gave the same result as in the lane on its left. |
| Red `≠` | The step gave a different result. The caption says which of the three causes it was. |
| `5/5` | The number of cases whose output matches their `.out` file. |
| Faded lane | The plan changed, so the lane is out of date until it runs again. |

## A plan stops before the details

A plan says what to build. A design says which parts do the work. Team rules say how to write the code. All three
are written before the code runs, so none of them holds the details that show up only when it runs. The bucket
returns keys in an order that nobody chose. The role lacks one permission. The database refuses an item over its
size limit.

You cannot list these details in advance. You can choose a build order that finds them early, while a change is
still cheap. And you can make sure that each new piece of code has a known answer to match.

## Layer 0 runs the whole path with fakes

The first thing you build is the whole path, from the input to the output, with a fake in place of every outside
part. A fake is the simplest implementation of a part. A bucket is a folder. A database is SQLite. A role is a list
of allowed actions. GitHub is a JSON file with one webhook body.

Before the code runs, you write cases. A case is two files: `<name>.in` holds an input, and `<name>.out` holds the
output that the plan expects for that input. A runner sends each `.in` through the path and fails when the result
differs from `.out`.

Layer 0 costs little, and it finds the first plan problems: a field that no part produces, a step with no stated
order, an interface that cannot carry what the next part needs.

## What belongs in an expected result

The `useful-tests` skill works with ordinary tests and layer cases. For a review without edits, ask
"Use useful-tests to review the draft suite. Which bugs could slip through? Which harmless changes would
break it? Show what each proposed removal would leave covered."

For example, a stale edit must return 412 and leave the saved draft untouched. A handler that overwrites
the draft and then returns 412 would pass a status check alone. Seed the draft, attempt the edit, then read
the stored draft independently.

| File | Contents |
| --- | --- |
| `stale-edit.in` | `{"saved":{"revision":3,"text":"original"},"edit":{"ifMatch":2,"text":"replacement"}}` |
| `stale-edit.out` | `{"status":412,"saved":{"revision":3,"text":"original"}}` |

The exact revision here is controlled input. The error message, theme and build number can change freely
unless a separate requirement covers them.

## A dependency upgrade

Suppose a Markdown library moves from 1.3.0 to 2.5.9. The preview must still build and open links.
Run the build with the installed library. Render the post and follow its link. Both releases should pass
these same files if they work.

| File | Contents |
| --- | --- |
| `open-link.in` | `{"post":"[Guide](/guide)","action":"click Guide"}` |
| `open-link.out` | `{"destination":"/guide"}` |

If the About page promises the installed version, check its rendered label against the release manifest.
A stale label should fail even when links still work.

## Each layer makes one part real

Layer 1 replaces one fake with the real part and runs the same cases. Layer 2 replaces the next one. You always
change one part, so a difference has one suspect.

A difference has one of three causes:

- The new code has a bug. You fix the code.
- The fake was wrong about the real part. You fix the fake, and layer 0 now behaves more like the real system.
- The plan was wrong. You go back.

## A wrong assumption goes back to layer 0

When a real part proves the plan wrong, you do not patch the current layer. You update the plan, then the cases,
then you run every layer again from layer 0. The fakes make that run fast, so going back costs minutes.

The method depends on one rule. A `.out` file changes only when the plan changes, in the same commit. If you edit a
`.out` to make a layer pass, the cases stop saying what the plan asked for.

A real part can also show that the path has one step too many, or one step too few. In the second animation, the
real bucket turns out to check each upload itself, so the step that read every report back leaves the plan. Later
the real DynamoDB table throttles a burst of writes, so the plan gets a queue. The queue starts as a gap in every
lane, runs as a fake, and becomes real in a layer of its own. Each change is made in the
plan first. Then it moves through every lane, one lane at a time, in both workflows. The third workflow starts from the
changed plan.

<img src="page/layers-changes-light.gif" width="920" alt="Animation: a strip above the lanes shows the plan as a chain of steps. Layer 2 shows that the Verify step is not needed: it is crossed out in the plan and in every lane, and the lanes run again without it. In workflow 2, the real table shows that a part is missing: a Queue part appears in the plan and as a gap in all seven lanes. The gap fills lane by lane with a fake queue, and a later layer makes the queue real. A third workflow starts from plan v3, and at the end all ten lanes match.">

The second animation uses the same marks, and five more:

| In the animation | Meaning |
| --- | --- |
| Strip of boxes at the top | The plan, as a chain of steps, with its version. |
| Outlined square | A step of our own code. It has no fake. |
| Red `×` on a square | A step that is not needed. It leaves each lane when the lane runs again. |
| Dashed orange square with `+` | A gap. The plan has a new part, and this lane has not run it yet. |
| Orange ring around a circle | The real part that showed the problem. |

The gap does not stay a square. It first becomes a dashed circle, because the new part starts as a fake. A later
layer makes it real, and from then on it is a filled purple circle.

## The same cases compare implementations side by side

The fake stays after its part is real. So from layer 1 on, two implementations of that part run the same cases.
The same setup handles a later change. Suppose the database starts as SQLite and must move to Postgres or to
DynamoDB. You add each one as a variant, run every case through every variant, and read one table: a row per case,
a column per variant.

Two variants that agree with each other can be wrong together. Each variant is right only when it matches `.out`.

## An example

A service receives a GitHub push, checks a role, stores a report in a bucket, and records a row in a database.

| Layer | Real parts | What it found |
| --- | --- | --- |
| 0 | none | The plan never said what the service answers when the bucket is down. |
| 1 | GitHub | Nothing. |
| 2 | GitHub, bucket | The bucket lists reports by key. The plan assumed upload order. Back to layer 0. |
| 3 | GitHub, bucket, role | The role lacked the permission to list. |
| 4 | all | Nothing. |

Later the database moves from SQLite to DynamoDB. The side-by-side run fails one case: a report over 400 KB,
which is the size limit of a DynamoDB item. The plan changes: the report body goes to the bucket, and the row
keeps its key.

## What this method borrows

None of the pieces is new. A thin version of the whole path is known as a walking skeleton. The `.out` files are
golden files. Running a new implementation next to the old one is a shadow run. The method fixes their order and
adds two rules: one real part per layer, and a wrong assumption goes back to layer 0.

The last layer, where every part is real, is the real run of the
[closed-loop](../contract-tests/skills/closed-loop/SKILL.md) skill. Until that layer passes, the honest
report is "checked with fakes up to layer N".

## Install

**Claude Code**

```sh
claude plugin marketplace add Shaked/ai
claude plugin install layers@shaked-plugins
```

**Codex**

```sh
codex plugin marketplace add Shaked/ai
codex plugin add layers@shaked-plugins
```
