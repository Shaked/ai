# Markdown

Pass a UTF-8 `.md` or `.markdown` file to the same command:

```bash
python3 <skill dir>/scripts/publish.py publish /absolute/path/to/notes.md --slug project-notes
```

| Result field | Use |
|---|---|
| `url` | The rendered page, with "View MD" and "Copy as MD" buttons. Give this link to people. |
| `markdown_view_url` | The same page, opened on the source view with `?view=md` |
| `markdown_url` | The raw source at `/docs/<slug>/source.md`, for machines. A browser may download it. |

- Headings, tables, lists, links, images and fenced code work. Mermaid fences show as code.
- Raw HTML is escaped and script links are off. The source is copied without changes.
- Linked local Markdown files are not published.

To add the two buttons to an HTML design, pass its source too. The HTML needs a closing body tag.
Use the original HTML, not a page that already has the buttons.

```bash
python3 <skill dir>/scripts/publish.py publish /absolute/path/to/document.html --slug project-document \
  --markdown-source /absolute/path/to/document.md
```

`index.html` and `source.md` are generated names, so an asset cannot use them.
