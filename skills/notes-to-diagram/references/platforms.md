# Platforms, Rendering and Export

What each platform can actually accept, where conversion is faithful and where it isn't, and how to drive the export scripts.

- [Platform overview](#platform-overview)
- [draw.io](#drawio)
- [Lucidchart](#lucidchart)
- [Conversion fidelity by diagram type](#conversion-fidelity-by-diagram-type)
- [Rendering images](#rendering-images)
- [The combined PDF](#the-combined-pdf)
- [Output folder layout](#output-folder-layout)

---

## Platform overview

| | Native file | Editable after import | Covers every diagram type |
|---|---|---|---|
| **Mermaid** | `.mmd` — yes, this is the source of truth | Text | Yes |
| **draw.io** | `.drawio` (mxGraph XML) — yes, generated directly | Real shapes | Node-edge types only (see fidelity table) |
| **Lucidchart** | None open to us | Real shapes | Via draw.io route |

The honest framing for a user: Mermaid is authored, draw.io is generated as real shapes, Lucidchart is *imported* — there is no Lucidchart file to hand over, and claiming otherwise sets up a failure at import time.

---

## draw.io

`.drawio` files are mxGraph XML. `scripts/build_drawio.py` generates them from a graph model, so the output is genuinely editable shapes rather than an embedded picture.

### Graph model

```json
{
  "title": "Returns process",
  "direction": "TD",
  "nodes": [
    {"id": "Start",  "label": "Customer opens return", "shape": "terminal"},
    {"id": "Window", "label": "Within 30 days?",       "shape": "decision"}
  ],
  "edges": [
    {"from": "Start", "to": "Window"},
    {"from": "Window", "to": "Reject", "label": "No", "dashed": true}
  ]
}
```

- `id` must be unique and is what edges reference; `label` is what the reader sees.
- `direction`: `TD` (default) or `LR`. `LR` suits wide, shallow processes.
- `shape`: `process`, `decision`, `terminal`, `datastore`, `document`, `io`, `entity`, `actor`, `external`, `note`. Unknown values fall back to `process`.
- `style` on a node appends raw mxGraph style (e.g. `"style": "fillColor=#dae8fc;"`).
- `dashed` on an edge for weak or optional relationships.

Map shapes from the same signals the flowchart playbook uses: a question becomes `decision`, an entry or exit point becomes `terminal`, a database becomes `datastore`, an external system becomes `external`.

### Layout

The script lays nodes out in ranks by longest path, centring each rank. It tolerates cycles (retry loops route back without breaking the layering) and dangling edges (skipped with a warning on stderr). Layout is deliberately plain — draw.io's own arrange tools do a better job once a human opens it, and a predictable grid is easier to fix than a clever layout that guessed wrong.

### Verifying

`.drawio` is XML, so it parses:

```bash
python3 -c "import xml.etree.ElementTree as ET; \
r=ET.parse('out/drawio/x.drawio').getroot(); \
print(len([c for c in r.findall('.//mxCell') if c.get('vertex')]), 'shapes')"
```

The shape count should match the node count in your inventory. If it doesn't, an edge referenced a node id you never defined.

---

## Lucidchart

Lucidchart has **no open authoring format** — nothing to write a `.lucid` file into. It has two import routes, and `scripts/build_lucid.py` prepares both.

### Route 1 — Diagram as code (Mermaid)

Lucidchart has a built-in "Diagram as code" panel that accepts Mermaid. Two limits matter:

- **Type coverage is a subset.** Flowchart, sequence, class, state, ERD, gantt and C4 are covered. gitGraph, pie, xychart, journey, mindmap, timeline and quadrant charts are not — those need the draw.io route.
- **The Mermaid version lags upstream.** Lucid tracks a specific version, so syntax that works in mermaid.live can still be rejected. When an import fails, simplify the newest syntax first (drop frontmatter config, `look`/`layout` options, and newer shape forms), then fall back to draw.io.

The script strips `---` frontmatter automatically, since a config block is the most common rejection cause.

Diagram as code requires a paid plan. On Free, use route 2.

### Route 2 — draw.io import

Lucidchart imports `.drawio` and `.xml` files produced by draw.io. This has no diagram-type restriction, which is why it's the recommended route whenever route 1 doesn't cover the type. The imported document opens as editable Lucid shapes.

Note for the user: on Lucid's Free plan, imported documents can be viewed but editing requires a paid subscription. Exact menu labels shift between plans and releases; the constant is that Lucid needs a draw.io-produced file.

### What to tell the user

Describe the bundle as what it is: "a Mermaid file you can paste into Lucidchart's Diagram as code panel, a .drawio file for its import path, and a short instructions file — Lucidchart has no file format we can write directly." That's accurate and sets expectations before they try.

---

## Conversion fidelity by diagram type

| Type | Mermaid | draw.io | Lucidchart route |
|---|---|---|---|
| Flowchart | Native | Full — shapes and labelled edges | Mermaid or draw.io |
| State | Native | Full — states as nodes, triggers as edge labels | Mermaid or draw.io |
| Class | Native | Good — one box per class; attributes go in the label, relationship arrow types simplify | Mermaid or draw.io |
| ERD | Native | Good — one box per entity; cardinality becomes an edge label rather than crow's feet | Mermaid or draw.io |
| C4 | Native | Good — containers as boxes, `external` shape for third parties; boundaries flatten | Mermaid or draw.io |
| Sequence | Native | Poor — no lifelines or activation bars in a node-edge model | Mermaid preferred |
| Gantt | Native | Poor — no time axis | Mermaid preferred |
| Git graph | Native | Poor — no branch lanes | draw.io only (Lucid Mermaid doesn't cover it) |
| Pie / bar | Native | Poor — not a graph | draw.io only |

**When draw.io fidelity is poor** and the user still asked for draw.io, don't force a misleading node-edge conversion. Either:

1. Deliver the Mermaid and rendered image for that diagram, and say in one line why a native draw.io version would misrepresent it (a sequence diagram without lifelines is not a sequence diagram); or
2. If they want *something* openable in draw.io, note that draw.io can insert Mermaid directly via **Arrange → Insert → Advanced → Mermaid**, and hand them the `.mmd` for that path.

Say which you did. Silently shipping a flattened sequence diagram as boxes-and-arrows is the failure to avoid here.

---

## Rendering images

`scripts/render_export.py` drives `mmdc` (mermaid-cli), which runs a headless Chrome.

```bash
python3 scripts/render_export.py out/mermaid \
    --formats svg,png,jpg --outdir out/images --pdf out/diagrams.pdf
```

- **`--formats`**: any of `svg,png,jpg,pdf`. JPG is produced by converting the PNG, so asking for jpg implies a png render (the intermediate is removed if you didn't ask for png).
- **`--scale`** (default 3): raster multiplier. 3 is crisp for slides and print; drop to 1–2 for quick previews of large diagrams.
- **`--background`** (default `white`): use `transparent` for PNG on coloured slides. JPG has no alpha, so transparent becomes white.
- **`--outdir`**: where images land. Pass a single `.mmd` instead of a folder to render just one.

**Which format when:** SVG for anything that will be zoomed, embedded in docs, or edited later — it stays sharp and has selectable text. PNG for slides, tickets and chat. JPG only when something downstream demands it; diagrams are flat-colour line art, which is exactly what JPEG compresses badly.

### When the toolchain is missing

`render_export.py` calls `scripts/ensure_renderer.py` before rendering. That script:

1. Looks for `mmdc` on PATH and in the usual npm-global locations.
2. Looks for Chrome via `PUPPETEER_EXECUTABLE_PATH`, puppeteer's cache, then system chromium.
3. Installs what's missing — `npm install -g @mermaid-js/mermaid-cli`, then `npx puppeteer browsers install chrome`, falling back to `apt-get install chromium` when running as root.
4. Caches the outcome in `~/.cache/notes-to-diagram/renderer.json`. Success is cached until the paths disappear; failure for six hours, so a blocked network isn't retried on every run.

Run `python3 scripts/ensure_renderer.py --status` to check without installing, or `--force` to retry a cached failure.

**When it can't be assembled** — most often no network in the container — rendering is skipped with the reason reported. Deliver the sources and say so plainly. The `.mmd` files render natively in GitHub, GitLab, VS Code, Notion, Obsidian and at mermaid.live, and the `.drawio` and Lucidchart bundle are unaffected, so the user still has four of the five deliverables.

---

## The combined PDF

`--pdf <path>` bundles the rendered rasters, one diagram per page, each page sized to its image with the diagram name as a footer caption. When both PNG and JPG exist for the same diagram, only one page is produced.

To bundle images that already exist without re-rendering:

```bash
python3 scripts/render_export.py --pdf-only out/images --pdf out/diagrams.pdf
```

SVGs are skipped in the PDF — the raster of the same diagram is used instead, so ask for `png` (or `jpg`) alongside `svg` whenever a PDF is wanted. Requesting `--formats svg --pdf ...` produces no PDF and warns.

Page order follows filename order. When a set of diagrams has a natural reading order, name the files with a numeric prefix (`01-context.mmd`, `02-container.mmd`) so the PDF reads correctly.

---

## Output folder layout

```
<output>/
├── mermaid/      <name>.mmd
├── drawio/       <name>.drawio
├── lucidchart/   <name>.mmd, <name>.drawio, IMPORT-<name>.md
├── images/       <name>.svg / .png / .jpg
└── diagrams.pdf
```

Keep the same `<name>` stem across every folder — it's what ties the Mermaid source, the draw.io file, the images and the PDF page together. Use a descriptive slug from the subject matter (`returns-process`, `order-schema`), not `diagram1`.

Only create the folders for platforms the user asked for. An empty `lucidchart/` folder is noise.
