---
name: layers
description: >
  Build a feature in layers: first the whole path end to end with every outside part faked, held to input files and
  expected output files, then one real part per layer against the same files. Use when a plan or design becomes code
  that touches outside systems, or when a build keeps finding details the plan missed.
---

# Skill: Build in layers

Run the whole path with fakes first. Make one part real at a time against the same files.

## Words
- **Part**: one piece of the path behind an interface: a store, a queue, a role check, an API.
- **Fake**: the simplest implementation of a part: memory, a file, SQLite. It keeps the rules the plan relies on.
- **Case**: one input and the output the plan expects for it, as files: `<name>.in` and `<name>.out`.
- **Layer**: the path with a known set of parts real. Layer 0 has none.

## Rules
- Apply `useful-tests` before writing cases. Include promised outcomes and invariants in `.out`. Leave out incidental details.
- The plan decides each `.out`, before the code runs. A recorded run becomes a `.out` only after you read it against
  the plan, line by line.
- One part becomes real per layer. With two, a difference has two suspects.
- The fake stays after its part is real. It is the fast run.
- A fake says no where the real part would: a role without the permission is refused, a missing object is an error.
- Never edit a `.out` to make a layer pass. A `.out` changes only with the plan, in the same commit.
- Unit tests are not layers.

## Steps
1. **Name the path.** From the plan: the input, each part the input passes, and the output. Write one line per part
   with its interface: what the path asks, what the part answers, and how the part fails.
2. **Write the cases.** Put them in `tests/layers/cases/`. Start with the main path, one refusal, one empty input
   and one failure of a part. A case with several files is a folder with `in/` and `out/`.
3. **Build layer 0.** Every part is a fake, wired through the real entry point: the command or the handler.
   One runner reads each `.in`, runs the path, writes `<name>.actual` and fails on any difference from `.out`.
   Pass the clock, the ids and the random source in, so that two runs write the same bytes.
4. **Read the first differences as plan problems.** At layer 0 a difference is a missing field, an unclear order, or
   an interface that cannot carry what the next part needs. Fix the plan, then the cases, then the code.
5. **Make one part real.** Pick the part the plan knows least about. Use the nearest real thing that runs without a
   person: a local emulator or a container first, then a sandbox account, then the real service. Each is its own layer.
6. **Run the same cases on the new layer and on layer 0.** A difference has one of three causes:
   - The adapter of the new part has a bug. Fix the adapter.
   - The fake was wrong about the real part. Fix the fake, and run layer 0 again.
   - The plan was wrong. Go to step 7.
7. **Take a wrong assumption back to layer 0.** Update the plan, then the cases, then run every layer again from 0.
   Never patch the current layer around it. The pull request names the assumption that changed.
8. **Keep the ledger.** The host keeps `docs/layers.md` with one row per layer: the real parts, when the layer runs
   (every pull request, or main only), the cases that pass, and what the layer found.
9. **Report by layer.** Say "checked with fakes up to layer N" until the last layer has passed. A layer that needs a
   key, a paid call or a shared account waits for the owner's yes, and its row says "not run" until then.

To change the implementation of a part that is already real, use the `side-by-side` skill of this plugin.
