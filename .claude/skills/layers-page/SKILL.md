---
name: layers-page
description: >
  Change the "Coding in layers" page and keep its three copies the same: the page in this repository, the
  recorded animation in the plugin's README, and the artifact on claude.ai. Use for any edit to plugins/layers/page/index.html,
  or when its animation check fails.
---

# Skill: Update the layers page

The page `plugins/layers/page/index.html` is the source. Two things are made from it: the recorded animation
(one GIF for each of the page's two animations, `layers-light.gif` and `layers-changes-light.gif`, beside the
page and shown in `plugins/layers/README.md`), and the
artifact [Coding in layers](https://claude.ai/artifact/P9dGjj72PtU2f6pJZanzwg). GitHub runs no scripts in a
README, so the README shows the recording. Shaked chose the light recording for every reader (2026-12-31), so the
script records in light only.

## Rules
- Edit only `plugins/layers/page/index.html`. Never edit a GIF or `plugins/layers/page/animation.json` by hand.
- One change updates all three: the page, the recording, the artifact. Do them in one pull request and one turn.
- Follow the `artifact-style` skill for colors, type and the widths to check.

## Steps
1. Edit `plugins/layers/page/index.html`.
2. Look at the page at 390, 760 and 1200 px wide, in light and in dark.
3. Record: `node plugins/layers/page/record.mjs`. It needs Playwright and `ffmpeg`. In a cloud session, start it with
   `NODE_PATH=/opt/node-tools/node_modules`. It plays every frame of both animations, writes the two GIFs, and writes
   the hash of the page to `plugins/layers/page/animation.json`.
4. Open one frame of each GIF and check that no text is cut off. Look for the longest caption.
5. Run `python3 -m unittest evals/test_layers_animation.py`. It fails when the page changed after the last
   recording.
6. Update the artifact from the same file, with the artifact tool that publishes from files: its slug is
   `b35d5a8a-8168-4a03-8bf6-da244b291a3f`, and the file is served as `index.html`. Only its owner can do this.
   If you cannot, say so in the reply, and name the artifact as not updated.
7. Commit the page, the two GIFs and `animation.json` together.
8. Report which of the three you updated.

## When the page's shape changes
`record.mjs` reads each animation through three ids: `scrub` (the slider, whose `max` is the last frame), `board`
and `caption`. The second animation uses the same ids with `2` at the end. Keep them, or change the script in the
same commit. A third animation needs an entry in `SCENES` of the script, its GIFs in `GIFS` of the check, and a
picture in the README.
