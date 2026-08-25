# Input Handling

Read this when `scripts/extract_points.py` returns something messy, empty, or surprising. Otherwise the script's default output is enough.

## Quick reference

| Format | Extractor | Watch out for |
|---|---|---|
| `.txt`, `.md` | Read directly | Indentation carries hierarchy — preserve it |
| `.docx` | `python-docx` | Tables and comments are separate from paragraphs |
| `.pdf` | `pdfplumber`, fallback `pypdf` | Scanned pages yield nothing; columns interleave |
| `.xlsx`, `.xlsm` | `openpyxl` | Multiple sheets, merged cells, formulas vs values |
| `.csv`, `.tsv` | `pandas` / `csv` | Delimiter and encoding guessing |
| `.pptx` | `python-pptx` | Speaker notes often hold the real detail |
| `.json` | `json` | Structure may already *be* the diagram |
| `.html` | `BeautifulSoup` | Nav/footer boilerplate |
| Pasted text | Already in context | Chat formatting may have flattened indentation |

Anything else: try `markitdown` (installed in most environments), which converts a wide range of formats to Markdown.

## Per-format notes

### Word (.docx)
The script pulls paragraphs *and* tables, in document order where possible. Two things it can miss and you may need to go after directly:
- **Tracked changes / comments** — sometimes hold the corrections that supersede the body text. If the doc looks like a draft under review, check `word/comments.xml` inside the zip.
- **Heading structure** — headings often map to diagram grouping (subgraphs, sections, C4 boundaries). The script prefixes headings with `#` so you can see the hierarchy; use it.

### PDF
- If extraction returns very little text relative to page count, the PDF is scanned. Rasterize pages and read them visually rather than fighting the text layer:
  ```bash
  pdftoppm -png -r 150 -f 1 -l 3 input.pdf /tmp/page
  ```
  Then view the PNGs.
- Two-column layouts interleave badly in linear extraction. `pdfplumber` with a crop box per column fixes it; `--pages` on the script narrows the damage while you check.
- Diagrams already in the PDF won't extract as text. If the user's "rough points" are actually an existing diagram image, view the page and read it visually.

### Excel (.xlsx)
Spreadsheets are the highest-signal input for ERDs and Gantts — the structure is usually already there.
- `--list-sheets` first when the workbook has more than one tab. Sheet names frequently *are* the entities.
- The script reads computed values, not formulas. If a cell shows blank where a formula should be, the file was written without cached values — say so rather than treating it as an empty field.
- Merged cells produce a value in the top-left cell and blanks elsewhere; the script forward-fills those, which is right for grouped/section layouts and wrong if the blanks were meaningful. Check the raw grid if a column looks suspiciously repetitive.
- A header row plus typed columns maps directly: sheet → entity, header → attribute, repeated foreign values → FK.

### CSV / TSV
- Encoding: try `utf-8`, then `utf-8-sig` (Excel exports carry a BOM), then `latin-1`. The script does this automatically.
- A two-column file of label + number is chart material. A file with an id column and reference columns is ERD material.

### PowerPoint (.pptx)
Slide bullets are terse; the speaker notes usually carry the actual relationships. The script extracts both and labels which is which.

### Pasted text
Chat interfaces flatten nested bullets. If the pasted points look like they *were* hierarchical (repeated dashes, inconsistent indent), ask about the intended nesting rather than guessing — nesting is what becomes subgraphs, composite states, and sections.

## Cleaning extracted text

Rough notes carry material that is not part of the subject. Strip before building the inventory:

- Attendee lists, dates, "notes by …", document headers/footers, page numbers
- Action items and TODOs about the *process* ("Priya to confirm with legal") — unless they mark a genuine gap, in which case they belong in the gaps list, not the diagram
- Repeated boilerplate from PDF headers
- Slide numbers, "Confidential", watermarks

Keep, even when it looks like noise:
- Anything with a number, date, or duration — it's likely a Gantt or chart value
- Parenthetical asides — they often hold cardinality ("(usually 3-5 per order)")
- Struck-through or "old approach" sections — read them, then confirm whether they're superseded before dropping them

## When extraction fails entirely

1. Check the file is what its extension claims: `file <path>`.
2. Check size — a 0-byte or truncated upload is common.
3. Try `markitdown <path>` as a generic fallback.
4. For anything image-based, view it directly rather than parsing.
5. If none of that works, tell the user what you tried and ask them to paste the points in. Don't produce a diagram from a partial extraction without saying that's what happened.
