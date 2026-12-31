---
name: artifact-style
description: >
  The owner's colors, type and theme for every artifact and standalone HTML page. Use before you write, publish
  or restyle an artifact, a report page, a visual explainer or a mock that the owner will open in a browser.
---

# Skill: Artifact style

Every page the owner opens looks like one set: white paper, violet actions, system type, and a dark theme with
the same care. `<skill dir>` is this file's folder.

## When another style wins
- The owner asks for another look in this request.
- The host repository has its own `DESIGN.md`, and the page shows that product. Use the host's file.
- The page is made from an artifact type that brings its own style, such as a deck or a document.

## Rules
- Copy `<skill dir>/references/tokens.css` to the top of the page's `<style>`, unchanged. Style every element
  through these tokens. Add a token for a new role. Never write a color straight into a rule.
- Both themes work. The tokens follow `data-theme` on the root element, then the device setting.
- Set the body background to `--paper` and the text to `--text`.
- Violet (`--action`) marks what the reader can press, and the one thing a picture is about. Body text stays
  `--text`, and secondary text stays `--muted`.
- A page may open with one band in `--band` with `--on-band` text. Keep the band's secondary text at 4.5 to 1.
- State colors (`--success`, `--warning`, `--error`) always come with a word or a symbol.
- Use the system fonts in the tokens. Load no web font. Headings use `--display` at weight 700.
- Use `--border` for the edge of a control, and `--rule` for a line that only separates.
- The focus ring is 2 px of `--focus` with a 2 px offset.
- The page is one column, at most 960 px wide, with a side gutter of at least 16 px.

## Before you publish
1. Open the page at 390, 760 and 1200 px wide, in light and in dark. Take a screenshot of each.
2. Check that the page does not scroll sideways. A wide table or diagram scrolls inside its own box, and its
   row labels stay in view.
3. Check that no text is cut off, and that every control shows its focus ring.
4. Say in the reply which widths and themes you checked.

## Where the values come from
The tokens repeat the palette of `DESIGN.md` in x-thread-draft-tool. When that palette changes, change
`tokens.css` in the same week, and say so in the pull request.
