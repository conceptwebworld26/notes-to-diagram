#!/usr/bin/env python3
"""Prepare a Lucidchart import bundle from a Mermaid source.

Usage:
    python3 build_lucid.py out/mermaid/returns.mmd \
        --drawio out/drawio/returns.drawio --outdir out/lucidchart

Lucidchart has no open authoring format, so there is nothing to "write a
.lucid file" into. It offers two real import routes, and this script
prepares both plus the instructions:

  1. Diagram as code (Mermaid) - paste the .mmd into Lucidchart's
     "Diagram as code" panel. Supports a subset of diagram types.
  2. draw.io import - upload the .drawio file. Works for any diagram,
     including the types Mermaid-in-Lucid does not cover.

The script checks the diagram type against what Lucid's Mermaid support
covers and says which route to use, rather than letting the user discover
the gap after a failed import.
"""

import argparse
import os
import re
import shutil
import sys

# Types Lucidchart's "Diagram as code" panel covers. Verified against
# Lucid's help centre; they lag upstream Mermaid, so treat anything
# outside this list as draw.io-only.
LUCID_MERMAID_OK = {
    "flowchart": "Flowchart",
    "graph": "Flowchart",
    "sequenceDiagram": "Sequence",
    "classDiagram": "Class",
    "stateDiagram-v2": "State",
    "stateDiagram": "State",
    "erDiagram": "Entity relationship",
    "gantt": "Gantt",
    "C4Context": "C4",
    "C4Container": "C4",
    "C4Component": "C4",
}

LUCID_MERMAID_NO = {
    "gitGraph": "git graphs",
    "pie": "pie charts",
    "xychart-beta": "bar/line charts",
    "journey": "user journeys",
    "mindmap": "mindmaps",
    "timeline": "timelines",
    "quadrantChart": "quadrant charts",
}


def detect_type(text):
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("%%") or line == "---":
            continue
        for t in sorted(
            list(LUCID_MERMAID_OK) + list(LUCID_MERMAID_NO), key=len, reverse=True
        ):
            if line == t or line.startswith(t + " ") or line.startswith(t + ":"):
                return t
        return line.split()[0]
    return None


def strip_frontmatter(text):
    """Lucid's parser is stricter than upstream Mermaid; a config
    frontmatter block is the most common thing it rejects."""
    lines = text.splitlines()
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                return "\n".join(lines[i + 1:]).lstrip("\n"), True
    return text, False


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mmd", help="source .mmd file")
    ap.add_argument("--drawio", help="matching .drawio file, for the import route")
    ap.add_argument("--outdir", default="out/lucidchart")
    args = ap.parse_args()

    text = open(args.mmd, encoding="utf-8").read()
    stem = os.path.splitext(os.path.basename(args.mmd))[0]
    dtype = detect_type(text)
    os.makedirs(args.outdir, exist_ok=True)

    body, stripped = strip_frontmatter(text)
    mmd_out = os.path.join(args.outdir, f"{stem}.mmd")
    with open(mmd_out, "w", encoding="utf-8") as fh:
        fh.write(body if body.endswith("\n") else body + "\n")

    drawio_out = None
    if args.drawio and os.path.exists(args.drawio):
        drawio_out = os.path.join(args.outdir, os.path.basename(args.drawio))
        shutil.copy2(args.drawio, drawio_out)

    supported = dtype in LUCID_MERMAID_OK
    label = LUCID_MERMAID_OK.get(dtype, LUCID_MERMAID_NO.get(dtype, dtype))

    notes = []
    if stripped:
        notes.append(
            "- Removed the `---` config/frontmatter block: Lucid's Mermaid "
            "parser commonly rejects it. Theming is applied in Lucid instead."
        )
    if not supported:
        notes.append(
            f"- Lucid's Mermaid panel does not cover {label}. Use the draw.io "
            "route below, which has no type restriction."
        )
    notes.append(
        "- Lucid tracks a specific Mermaid version and lags upstream, so a "
        "diagram valid in mermaid.live can still be rejected. If that happens, "
        "simplify the newest syntax first, then fall back to the draw.io route."
    )
    notes.append(
        "- Diagram as code needs a paid plan (Individual, Team or Enterprise). "
        "On Free, use the draw.io route."
    )

    route_1 = f"""### Route 1 - Diagram as code (Mermaid){'' if supported else '  [not available for this diagram]'}

1. Open your Lucidchart document.
2. Click the **Diagram as code** icon in the left toolbar.
3. Paste the contents of `{stem}.mmd`.
4. Generate, then edit on canvas. To change it later, reopen the code editor -
   editing the shapes directly does not update the code.
"""

    route_2 = f"""### Route 2 - draw.io import{' (recommended for this diagram)' if not supported else ''}

1. In Lucidchart, go to your documents area and choose the **draw.io /
   diagrams.net** import option.
2. Upload `{os.path.basename(drawio_out) if drawio_out else stem + '.drawio'}`.
3. Open the imported document and refine it.

Menu labels shift between plans and releases; the constant is that you need a
.drawio or .xml file produced by draw.io, which is what this bundle contains.
""" if drawio_out else """### Route 2 - draw.io import

No .drawio file was supplied to this bundle. Generate one with
`build_drawio.py` and re-run to enable this route.
"""

    readme = f"""# Import into Lucidchart - {stem}

Diagram type: **{label}**
Recommended route: **{'Diagram as code (Mermaid)' if supported else 'draw.io import'}**

{route_1}
{route_2}
## Notes

{chr(10).join(notes)}
"""

    readme_path = os.path.join(args.outdir, f"IMPORT-{stem}.md")
    with open(readme_path, "w", encoding="utf-8") as fh:
        fh.write(readme)

    print(f"wrote {mmd_out}")
    if drawio_out:
        print(f"wrote {drawio_out}")
    print(f"wrote {readme_path}")
    print(
        f"diagram type {dtype!r}: "
        + ("Mermaid route available" if supported else "draw.io route only")
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
