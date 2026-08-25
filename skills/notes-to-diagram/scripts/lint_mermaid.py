#!/usr/bin/env python3
"""Static checks for Mermaid diagrams.

Usage:
    python3 lint_mermaid.py diagram.mmd
    python3 lint_mermaid.py diagram.mmd --strict     # also show style warnings
    cat diagram.mmd | python3 lint_mermaid.py -

Catches the mistakes that render as a blank box or a silently wrong diagram:
unclosed blocks, reserved words used as node ids, dangling references,
unbalanced brackets, unlabelled required fields.

Exit code 0 if no errors, 1 if any error. Warnings never fail the run.
A clean pass means no *known* breakers - it is not a full parser.
"""

import argparse
import re
import sys

KNOWN_TYPES = [
    "flowchart", "graph", "sequenceDiagram", "classDiagram", "erDiagram",
    "stateDiagram-v2", "stateDiagram", "gitGraph", "gantt", "pie",
    "journey", "xychart-beta", "mindmap", "timeline", "quadrantChart",
    "requirementDiagram", "sankey-beta", "block-beta", "packet-beta",
    "C4Context", "C4Container", "C4Component", "C4Dynamic", "C4Deployment",
]

# Flowchart ids that collide with Mermaid keywords.
RESERVED_IDS = {
    "end", "graph", "subgraph", "class", "classdef", "click", "style",
    "linkstyle", "default", "call", "href", "direction",
}

BLOCK_OPENERS = {
    "sequenceDiagram": ("alt", "opt", "loop", "par", "critical", "rect", "break", "box"),
    "stateDiagram-v2": (),
}


class Report:
    def __init__(self):
        self.errors = []
        self.warnings = []

    def error(self, line_no, msg):
        self.errors.append((line_no, msg))

    def warn(self, line_no, msg):
        self.warnings.append((line_no, msg))


def strip_labels(line):
    """Blank out quoted strings and |edge labels| so punctuation inside
    them doesn't trip the structural checks."""
    line = re.sub(r'"[^"]*"', '""', line)
    line = re.sub(r"\|[^|]*\|", "||", line)
    return line


def detect_type(lines):
    for i, raw in enumerate(lines):
        line = raw.strip()
        if not line or line.startswith("%%"):
            continue
        if line == "---":  # frontmatter
            continue
        for t in sorted(KNOWN_TYPES, key=len, reverse=True):
            if line == t or line.startswith(t + " ") or line.startswith(t + ":"):
                return t, i
        return None, i
    return None, 0


def strip_frontmatter(lines):
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                return lines[i + 1:], i + 1
    return lines, 0


# --------------------------------------------------------------- universal ---
def check_universal(lines, rep):
    for n, raw in enumerate(lines, start=1):
        line = raw.rstrip()
        if line.strip().startswith("%%"):
            if "{" in line or "}" in line:
                rep.error(n, "braces inside a %% comment can break parsing")
            continue
        if "\t" in line:
            rep.warn(n, "tab character - use spaces")

        probe = strip_labels(line)
        for open_c, close_c, name in (("[", "]", "square"), ("(", ")", "round")):
            if probe.count(open_c) != probe.count(close_c):
                rep.error(n, f"unbalanced {name} brackets")
        if line.count('"') % 2:
            rep.error(n, "odd number of double quotes")


def check_blocks(lines, dtype, rep):
    """alt/loop/opt/par/subgraph/state blocks must be closed with `end`."""
    openers = []
    if dtype == "sequenceDiagram":
        keywords = BLOCK_OPENERS["sequenceDiagram"]
    elif dtype in ("flowchart", "graph"):
        keywords = ("subgraph",)
    else:
        keywords = ()

    for n, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("%%"):
            continue
        first = line.split()[0].rstrip(":")
        if keywords and first in keywords:
            openers.append((n, first))
        elif first == "end":
            if not openers:
                rep.error(n, "`end` with no matching block opener")
            else:
                openers.pop()

    for n, kw in openers:
        rep.error(n, f"`{kw}` block is never closed with `end`")


def check_braces(lines, rep):
    """Brace-delimited bodies (class, erDiagram, state, C4 boundary)."""
    depth = 0
    opened_at = []
    for n, raw in enumerate(lines, start=1):
        if raw.strip().startswith("%%"):
            continue
        line = re.sub(r'"[^"]*"', '""', raw)
        # ER cardinality (`||--o{`, `|--|{`) contains braces that are not blocks,
        # and must be removed before pipe-label stripping would swallow it.
        line = re.sub(r"[|}o{]{1,2}[-.]{2}[|}o{]{1,2}", " ", line)
        line = re.sub(r"\|[^|]*\|", "||", line)
        for ch in line:
            if ch == "{":
                depth += 1
                opened_at.append(n)
            elif ch == "}":
                depth -= 1
                if depth < 0:
                    rep.error(n, "closing `}` with no matching `{`")
                    depth = 0
                elif opened_at:
                    opened_at.pop()
    for n in opened_at:
        rep.error(n, "`{` block is never closed with `}`")


# --------------------------------------------------------------- flowchart ---
NODE_DEF = re.compile(r"([A-Za-z_][\w-]*)\s*(\[\[|\[\(|\[\/|\[\\|\[|\(\(|\(\[|\(|\{\{|\{|>)")
EDGE = re.compile(r"(-{2,}>|-{3,}|-\.-+>|={2,}>|~{3,}|--[ox]|-\.->)")


def check_flowchart(lines, first_line, rep):
    header = lines[first_line].strip()
    if not re.match(r"^(flowchart|graph)\s+(TB|TD|BT|LR|RL)\b", header):
        rep.warn(first_line + 1, "no direction given; defaults vary - use `flowchart TD` or `LR`")

    defined = {}
    referenced = {}

    for n, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("%%") or line.startswith("subgraph") or line == "end":
            continue
        if line.split()[0] in ("style", "classDef", "class", "click", "linkStyle", "direction"):
            continue

        for m in NODE_DEF.finditer(line):
            defined.setdefault(m.group(1), n)

        probe = strip_labels(line)
        # Remove node bodies so ids inside labels aren't counted twice.
        probe = re.sub(r"\[[^\]]*\]|\([^)]*\)|\{[^}]*\}", "", probe)
        if EDGE.search(probe):
            for token in re.findall(r"[A-Za-z_][\w-]*", probe):
                referenced.setdefault(token, n)

    for token, n in referenced.items():
        if token.lower() in RESERVED_IDS:
            rep.error(n, f"`{token}` is a Mermaid keyword and cannot be a node id - rename it")

    for node, n in defined.items():
        if node.lower() in RESERVED_IDS:
            rep.error(n, f"`{node}` is a Mermaid keyword and cannot be a node id - rename it")

    # Near-duplicate ids differing only by case are usually a typo that
    # silently creates a second, disconnected node.
    seen = {}
    for node in list(defined) + list(referenced):
        key = node.lower()
        if key in seen and seen[key] != node:
            rep.warn(
                defined.get(node, referenced.get(node, 0)),
                f"`{node}` and `{seen[key]}` differ only by case - these are two separate nodes",
            )
        seen.setdefault(key, node)

    for n, raw in enumerate(lines, start=1):
        if re.search(r"-{2,}[ox][A-Za-z_]", raw):
            rep.warn(n, "`--o`/`--x` is an edge type; add a space before the node id")


# ---------------------------------------------------------------- sequence ---
def check_sequence(lines, rep):
    declared = set()
    used = {}
    for n, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("%%"):
            continue
        m = re.match(r"(participant|actor)\s+(\S+)", line)
        if m:
            declared.add(m.group(2))
            continue
        m = re.match(r"([^\->:]+?)\s*(-{1,2}>>?|-\)|-x|--?>|-{2}\))\s*([^:]+?)\s*:", line)
        if m:
            used.setdefault(m.group(1).strip(), n)
            used.setdefault(m.group(3).strip().lstrip("+-"), n)

    if declared:
        for name, n in used.items():
            if name not in declared:
                rep.warn(
                    n,
                    f"`{name}` is messaged but never declared - it will render, "
                    "but ordering follows first use",
                )

    for n, raw in enumerate(lines, start=1):
        line = raw.strip()
        if re.match(r"^(alt|else|opt|loop|par|and|critical|option|break)\b", line):
            if len(line.split(None, 1)) < 2 and not line.startswith(("else", "and")):
                rep.warn(n, f"`{line}` has no condition label")


# --------------------------------------------------------------------- erd ---
ER_REL = re.compile(
    r"^\s*(\w+)\s+([|}o][|o{]|[|}o]\|)?([-.]{2})([|o{][|o]?|\|[|{o]?)\s+(\w+)\s*:\s*(.+)$"
)
ER_CARD_LEFT = {"|o", "||", "}o", "}|"}
ER_CARD_RIGHT = {"o|", "||", "o{", "|{"}


def check_erd(lines, rep):
    in_block = False
    for n, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("%%") or line.startswith("erDiagram"):
            continue
        if line.endswith("{"):
            in_block = True
            continue
        if line == "}":
            in_block = False
            continue

        if in_block:
            parts = re.sub(r'"[^"]*"', "", line).split()
            if len(parts) < 2:
                rep.error(n, f"attribute line needs a type and a name: {line!r}")
            elif len(parts) > 2:
                for key in parts[2:]:
                    if key.strip(",") not in ("PK", "FK", "UK"):
                        rep.warn(n, f"unexpected key marker {key!r} (expected PK, FK or UK)")
            continue

        if "--" in line or ".." in line:
            if ":" not in line:
                rep.error(n, "relationship needs a `: label` describing it")
                continue
            body = line.split(":")[0]
            m = re.search(r"([|}o][|o{])([-.]{2})([|o{][|o{])", body)
            if not m:
                rep.error(n, f"cardinality symbols look malformed: {body.strip()!r}")
            else:
                if m.group(1) not in ER_CARD_LEFT:
                    rep.error(n, f"left cardinality {m.group(1)!r} invalid (use |o ||  }}o  }}|)")
                if m.group(3) not in ER_CARD_RIGHT:
                    rep.error(n, f"right cardinality {m.group(3)!r} invalid (use o| || o{{ |{{)")


# ------------------------------------------------------------------- state ---
def check_state(lines, rep):
    text = "\n".join(lines)
    if "[*]" not in text:
        rep.warn(0, "no `[*]` start or end state - state diagrams normally have both")
    for n, raw in enumerate(lines, start=1):
        line = raw.strip()
        if "-->" in line and not line.startswith(("%%", "state")):
            if "[*]" in line:  # start/end transitions carry no trigger
                continue
            if ":" not in line:
                rep.warn(n, "transition has no trigger label after `:`")


# ----------------------------------------------------------------- gitgraph ---
def check_gitgraph(lines, rep):
    branches = {"main", "master"}
    current = "main"
    for n, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("%%") or line.startswith("gitGraph"):
            continue
        parts = line.split()
        cmd = parts[0]
        if cmd == "branch" and len(parts) > 1:
            branches.add(parts[1])
            current = parts[1]
        elif cmd in ("checkout", "switch") and len(parts) > 1:
            if parts[1] not in branches:
                rep.error(n, f"checkout of undefined branch `{parts[1]}`")
            current = parts[1]
        elif cmd == "merge" and len(parts) > 1:
            if parts[1] not in branches:
                rep.error(n, f"merge of undefined branch `{parts[1]}`")
            if parts[1] == current:
                rep.error(n, f"merging `{parts[1]}` into itself - checkout the target branch first")


# -------------------------------------------------------------------- gantt ---
def check_gantt(lines, rep):
    text = "\n".join(lines)
    if "dateFormat" not in text:
        rep.error(0, "gantt needs a `dateFormat` line (e.g. `dateFormat YYYY-MM-DD`)")

    ids = set()
    deps = []
    for n, raw in enumerate(lines, start=1):
        line = raw.strip()
        if ":" not in line or line.startswith(("%%", "title", "section", "dateFormat", "axisFormat", "excludes", "tickInterval")):
            continue
        body = line.split(":", 1)[1]
        fields = [f.strip() for f in body.split(",")]
        tags = {"done", "active", "crit", "milestone"}
        candidate = [f for f in fields if f and f not in tags]
        if candidate and not re.match(r"^(after\s|\d{4}-|\d+[dwhm]$)", candidate[0]):
            ids.add(candidate[0])
        for f in fields:
            if f.startswith("after "):
                deps.extend(f.split()[1:])

    for dep in deps:
        if dep not in ids:
            rep.error(0, f"task depends on `after {dep}` but no task has id `{dep}`")


# ---------------------------------------------------------------------- pie ---
def check_pie(lines, rep):
    for n, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith(("%%", "pie", "title")):
            continue
        if ":" not in line:
            rep.error(n, f"pie slice needs `\"Label\" : value`: {line!r}")
            continue
        label, _, value = line.partition(":")
        if not label.strip().startswith('"'):
            rep.error(n, "pie slice labels must be in double quotes")
        try:
            float(value.strip())
        except ValueError:
            rep.error(n, f"slice value {value.strip()!r} is not a number (drop any % sign)")


# --------------------------------------------------------------------- main ---
def lint(text, strict=False):
    rep = Report()
    all_lines = text.splitlines()
    lines, offset = strip_frontmatter(all_lines)

    dtype, first = detect_type(lines)
    if dtype is None:
        rep.error(
            first + 1,
            "first line does not declare a known diagram type "
            "(flowchart, sequenceDiagram, classDiagram, erDiagram, ...)",
        )
        return rep

    check_universal(lines, rep)
    check_blocks(lines, dtype, rep)
    check_braces(lines, rep)

    if dtype in ("flowchart", "graph"):
        check_flowchart(lines, first, rep)
    elif dtype == "sequenceDiagram":
        check_sequence(lines, rep)
    elif dtype == "erDiagram":
        check_erd(lines, rep)
    elif dtype.startswith("stateDiagram"):
        check_state(lines, rep)
    elif dtype == "gitGraph":
        check_gitgraph(lines, rep)
    elif dtype == "gantt":
        check_gantt(lines, rep)
    elif dtype == "pie":
        check_pie(lines, rep)

    if len([l for l in lines if l.strip() and not l.strip().startswith("%%")]) < 2:
        rep.error(first + 1, "diagram has a type but no content")

    return rep


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("file", help="path to .mmd/.mermaid file, or - for stdin")
    ap.add_argument("--strict", action="store_true", help="show style warnings too")
    args = ap.parse_args()

    text = sys.stdin.read() if args.file == "-" else open(args.file, encoding="utf-8").read()

    # Allow linting a fenced block pasted straight from a message.
    fence = re.search(r"```(?:mermaid)?\n(.*?)```", text, re.S)
    if fence:
        text = fence.group(1)

    rep = lint(text, args.strict)

    def where(n):
        return f"line {n}" if n else "diagram"

    for n, msg in sorted(rep.errors):
        print(f"ERROR   {where(n)}: {msg}")
    if args.strict:
        for n, msg in sorted(rep.warnings):
            print(f"warning {where(n)}: {msg}")

    if rep.errors:
        print(f"\n{len(rep.errors)} error(s).")
        return 1
    hidden = "" if args.strict else f" ({len(rep.warnings)} warning(s), re-run with --strict)"
    print(f"OK - no known syntax breakers{hidden if rep.warnings else ''}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
