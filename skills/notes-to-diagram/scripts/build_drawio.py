#!/usr/bin/env python3
"""Build a native draw.io (.drawio) file from a graph model.

Usage:
    python3 build_drawio.py graph.json -o out/drawio/returns.drawio

The input is the same node/edge model the skill already builds as its
extraction inventory, so nothing is parsed out of Mermaid:

{
  "title": "Returns process",
  "direction": "TD",                     // TD | LR
  "nodes": [
    {"id": "Start",  "label": "Customer opens return", "shape": "terminal"},
    {"id": "Window", "label": "Within 30 days?",       "shape": "decision"},
    {"id": "Label",  "label": "Generate label",        "shape": "process"}
  ],
  "edges": [
    {"from": "Start", "to": "Window"},
    {"from": "Window", "to": "Label", "label": "Yes"}
  ]
}

Shapes: process, decision, terminal, datastore, document, io, entity,
        actor, external, note. Unknown shapes fall back to process.

Produces real, editable mxGraph shapes - not an embedded picture - so the
file opens in app.diagrams.net or draw.io desktop and can be imported into
Lucidchart via its draw.io import path.
"""

import argparse
import html
import json
import os
import sys
from collections import defaultdict, deque

# style, width, height
SHAPES = {
    "process":   ("rounded=0;whiteSpace=wrap;html=1;", 160, 60),
    "decision":  ("rhombus;whiteSpace=wrap;html=1;", 160, 90),
    "terminal":  ("rounded=1;arcSize=50;whiteSpace=wrap;html=1;", 160, 55),
    "datastore": ("shape=cylinder3;boundedLbl=1;backgroundOutline=1;size=15;whiteSpace=wrap;html=1;", 150, 80),
    "document":  ("shape=document;whiteSpace=wrap;html=1;", 160, 70),
    "io":        ("shape=parallelogram;perimeter=parallelogramPerimeter;whiteSpace=wrap;html=1;", 170, 60),
    "entity":    ("swimlane;childLayout=stackLayout;horizontal=1;startSize=30;html=1;", 180, 40),
    "actor":     ("shape=umlActor;verticalLabelPosition=bottom;verticalAlign=top;html=1;", 40, 70),
    "external":  ("rounded=0;dashed=1;whiteSpace=wrap;html=1;", 160, 60),
    "note":      ("shape=note;whiteSpace=wrap;html=1;size=14;", 150, 70),
}

H_GAP = 70
V_GAP = 90


def esc(text):
    return html.escape(str(text), quote=True)


def layer_nodes(nodes, edges):
    """Longest-path layering: every node sits below all its predecessors.

    Falls back gracefully on cycles (common in flowcharts with retry loops)
    by ignoring edges that would push a node above an already-placed one.
    """
    ids = [n["id"] for n in nodes]
    idset = set(ids)
    succ = defaultdict(list)
    indeg = {i: 0 for i in ids}

    for e in edges:
        if e["from"] in idset and e["to"] in idset:
            succ[e["from"]].append(e["to"])
            indeg[e["to"]] += 1

    level = {i: 0 for i in ids}
    queue = deque([i for i in ids if indeg[i] == 0]) or deque([ids[0]] if ids else [])
    seen = set(queue)
    processed = set()

    while queue:
        cur = queue.popleft()
        processed.add(cur)
        for nxt in succ[cur]:
            if nxt not in processed:  # ignore back-edges from cycles
                level[nxt] = max(level[nxt], level[cur] + 1)
            indeg[nxt] -= 1
            if indeg[nxt] <= 0 and nxt not in seen:
                queue.append(nxt)
                seen.add(nxt)

    # Any node unreached (disconnected or inside a cycle) goes after its
    # highest-level predecessor, or on level 0.
    for n in ids:
        if n not in seen:
            preds = [e["from"] for e in edges if e["to"] == n and e["from"] in level]
            level[n] = max((level[p] + 1 for p in preds), default=0)

    return level


def build(model):
    nodes = model.get("nodes", [])
    edges = model.get("edges", [])
    if not nodes:
        raise SystemExit("graph model has no nodes")

    direction = (model.get("direction") or "TD").upper()
    horizontal = direction in ("LR", "RL")

    level = layer_nodes(nodes, edges)
    by_level = defaultdict(list)
    for n in nodes:
        by_level[level[n["id"]]].append(n)

    geom = {}
    for lv in sorted(by_level):
        row = by_level[lv]
        # Width of this rank, used to centre it against the widest rank.
        sizes = [SHAPES.get(n.get("shape", "process"), SHAPES["process"])[1:] for n in row]
        span = sum(s[0] for s in sizes) + H_GAP * (len(row) - 1)
        cursor = -span / 2
        for n, (w, h) in zip(row, sizes):
            if horizontal:
                x = 40 + lv * (240 + H_GAP)
                y = 400 + cursor + w / 2 - h / 2
            else:
                x = 400 + cursor
                y = 40 + lv * (100 + V_GAP)
            geom[n["id"]] = (round(x), round(y), w, h)
            cursor += w + H_GAP

    cells = []
    for n in nodes:
        style, _, _ = SHAPES.get(n.get("shape", "process"), SHAPES["process"])
        if n.get("style"):
            style = style + n["style"]
        x, y, w, h = geom[n["id"]]
        cells.append(
            f'        <mxCell id="{esc(n["id"])}" value="{esc(n.get("label", n["id"]))}" '
            f'style="{style}" vertex="1" parent="1">\n'
            f'          <mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/>\n'
            f"        </mxCell>"
        )

    known = {n["id"] for n in nodes}
    for i, e in enumerate(edges):
        if e["from"] not in known or e["to"] not in known:
            print(
                f"[build_drawio] skipping edge {e['from']}->{e['to']}: unknown node",
                file=sys.stderr,
            )
            continue
        style = (
            "edgeStyle=orthogonalEdgeStyle;rounded=0;html=1;"
            "exitX=0.5;exitY=1;entryX=0.5;entryY=0;"
            if not horizontal
            else "edgeStyle=orthogonalEdgeStyle;rounded=0;html=1;"
        )
        if e.get("dashed"):
            style += "dashed=1;"
        cells.append(
            f'        <mxCell id="edge{i}" value="{esc(e.get("label", ""))}" '
            f'style="{style}" edge="1" parent="1" '
            f'source="{esc(e["from"])}" target="{esc(e["to"])}">\n'
            f'          <mxGeometry relative="1" as="geometry"/>\n'
            f"        </mxCell>"
        )

    body = "\n".join(cells)
    title = esc(model.get("title", "Diagram"))
    return f"""<mxfile host="notes-to-diagram" type="device">
  <diagram name="{title}" id="d1">
    <mxGraphModel dx="1100" dy="800" grid="1" gridSize="10" guides="1" tooltips="1" \
connect="1" arrows="1" fold="1" page="1" pageScale="1" pageWidth="1169" pageHeight="826" math="0" shadow="0">
      <root>
        <mxCell id="0"/>
        <mxCell id="1" parent="0"/>
{body}
      </root>
    </mxGraphModel>
  </diagram>
</mxfile>
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("model", help="graph model JSON, or - for stdin")
    ap.add_argument("-o", "--out", required=True, help="output .drawio path")
    args = ap.parse_args()

    raw = sys.stdin.read() if args.model == "-" else open(args.model, encoding="utf-8").read()
    model = json.loads(raw)

    xml = build(model)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(xml)
    print(f"wrote {args.out} ({len(model.get('nodes', []))} nodes, "
          f"{len(model.get('edges', []))} edges)")


if __name__ == "__main__":
    main()
