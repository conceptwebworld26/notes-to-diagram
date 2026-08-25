#!/usr/bin/env python3
"""Extract rough points as plain text from common document formats.

Usage:
    python3 extract_points.py notes.docx
    python3 extract_points.py spec.pdf --pages 1-4
    python3 extract_points.py data.xlsx --list-sheets
    python3 extract_points.py data.xlsx --sheet "Orders"
    python3 extract_points.py a.docx b.csv c.txt

Prints clean text to stdout. Headings are prefixed with '#' so document
hierarchy survives; spreadsheet rows come out pipe-delimited.
Missing optional libraries degrade to a clear message, not a traceback.
"""

import argparse
import csv
import io
import json
import os
import sys
import zipfile


def warn(msg):
    print(f"[extract_points] {msg}", file=sys.stderr)


# ---------------------------------------------------------------- text/md ---
def extract_text(path):
    for enc in ("utf-8", "utf-8-sig", "latin-1"):
        try:
            with open(path, encoding=enc) as fh:
                return fh.read()
        except UnicodeDecodeError:
            continue
    return ""


# ------------------------------------------------------------------- docx ---
def extract_docx(path):
    try:
        import docx
    except ImportError:
        return _docx_via_zip(path)

    doc = docx.Document(path)
    out = []

    # Walk body in document order so tables stay near their paragraphs.
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    body = doc.element.body
    for child in body.iterchildren():
        tag = child.tag.split("}")[-1]
        if tag == "p":
            para = Paragraph(child, doc)
            text = para.text.strip()
            if not text:
                continue
            style = (para.style.name or "").lower()
            if style.startswith("heading"):
                level = "".join(c for c in style if c.isdigit()) or "1"
                out.append(f"{'#' * int(level)} {text}")
            elif style.startswith("list"):
                out.append(f"- {text}")
            else:
                out.append(text)
        elif tag == "tbl":
            table = Table(child, doc)
            out.append("")
            for row in table.rows:
                cells = [c.text.strip().replace("\n", " ") for c in row.cells]
                if any(cells):
                    out.append(" | ".join(cells))
            out.append("")
    return "\n".join(out)


def _docx_via_zip(path):
    """Fallback when python-docx is unavailable: pull text nodes from XML."""
    import re

    try:
        with zipfile.ZipFile(path) as zf:
            xml = zf.read("word/document.xml").decode("utf-8", "ignore")
    except Exception as exc:
        warn(f"could not read docx: {exc}")
        return ""
    xml = re.sub(r"</w:p>", "\n", xml)
    xml = re.sub(r"<[^>]+>", "", xml)
    return "\n".join(line.strip() for line in xml.splitlines() if line.strip())


# -------------------------------------------------------------------- pdf ---
def parse_page_range(spec):
    if not spec:
        return None
    pages = set()
    for part in spec.split(","):
        part = part.strip()
        if "-" in part:
            lo, hi = part.split("-", 1)
            pages.update(range(int(lo), int(hi) + 1))
        elif part:
            pages.add(int(part))
    return pages


def extract_pdf(path, pages=None):
    text_parts = []
    try:
        import pdfplumber

        with pdfplumber.open(path) as pdf:
            total = len(pdf.pages)
            for i, page in enumerate(pdf.pages, start=1):
                if pages and i not in pages:
                    continue
                text_parts.append(f"--- page {i} ---")
                text_parts.append(page.extract_text() or "")
                for table in page.extract_tables() or []:
                    for row in table:
                        cells = [(c or "").strip().replace("\n", " ") for c in row]
                        if any(cells):
                            text_parts.append(" | ".join(cells))
    except ImportError:
        try:
            from pypdf import PdfReader
        except ImportError:
            warn("no pdfplumber or pypdf available")
            return ""
        reader = PdfReader(path)
        total = len(reader.pages)
        for i, page in enumerate(reader.pages, start=1):
            if pages and i not in pages:
                continue
            text_parts.append(f"--- page {i} ---")
            text_parts.append(page.extract_text() or "")
    except Exception as exc:
        warn(f"pdf extraction failed: {exc}")
        return ""

    body = "\n".join(text_parts)
    # Exclude our own page markers before judging how much real text came out.
    content = [p for p in text_parts if not p.startswith("--- page ")]
    real = "".join("".join(p.split()) for p in content)
    processed = len(pages) if pages else total
    if len(real) < 15 * max(1, processed):
        warn(
            "very little text extracted - this PDF is probably scanned. "
            "Rasterize and read visually: pdftoppm -png -r 150 file.pdf /tmp/page"
        )
    return body


# ------------------------------------------------------------------ excel ---
def list_sheets(path):
    import openpyxl

    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    return wb.sheetnames


def extract_xlsx(path, sheet=None):
    try:
        import openpyxl
    except ImportError:
        warn("openpyxl not available")
        return ""

    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    names = [sheet] if sheet else wb.sheetnames
    out = []
    for name in names:
        if name not in wb.sheetnames:
            warn(f"no sheet named {name!r}; available: {wb.sheetnames}")
            continue
        ws = wb[name]
        out.append(f"# Sheet: {name}")
        last = []
        for row in ws.iter_rows(values_only=True):
            cells = ["" if c is None else str(c).strip() for c in row]
            if not any(cells):
                continue
            # Forward-fill leading blanks left by merged cells.
            for i, c in enumerate(cells):
                if c == "" and i < len(last) and last[i] and i == 0:
                    cells[i] = last[i]
            out.append(" | ".join(cells))
            last = cells
        out.append("")
    return "\n".join(out)


# -------------------------------------------------------------------- csv ---
def extract_csv(path):
    raw = extract_text(path)
    if not raw:
        return ""
    try:
        dialect = csv.Sniffer().sniff(raw[:4096], delimiters=",;\t|")
        delim = dialect.delimiter
    except csv.Error:
        delim = "\t" if path.lower().endswith(".tsv") else ","
    out = []
    for row in csv.reader(io.StringIO(raw), delimiter=delim):
        cells = [c.strip() for c in row]
        if any(cells):
            out.append(" | ".join(cells))
    return "\n".join(out)


# -------------------------------------------------------------------- ppt ---
def extract_pptx(path):
    try:
        from pptx import Presentation
    except ImportError:
        warn("python-pptx not available")
        return ""
    prs = Presentation(path)
    out = []
    for i, slide in enumerate(prs.slides, start=1):
        out.append(f"# Slide {i}")
        for shape in slide.shapes:
            if shape.has_text_frame:
                text = shape.text_frame.text.strip()
                if text:
                    out.append(text)
            if getattr(shape, "has_table", False):
                for row in shape.table.rows:
                    cells = [c.text.strip() for c in row.cells]
                    if any(cells):
                        out.append(" | ".join(cells))
        notes = getattr(slide, "notes_slide", None)
        if notes is not None and notes.notes_text_frame.text.strip():
            out.append(f"[speaker notes] {notes.notes_text_frame.text.strip()}")
        out.append("")
    return "\n".join(out)


# ------------------------------------------------------------------- html ---
def extract_html(path):
    raw = extract_text(path)
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        import re

        return re.sub(r"<[^>]+>", " ", raw)
    soup = BeautifulSoup(raw, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header"]):
        tag.decompose()
    return "\n".join(
        line.strip() for line in soup.get_text("\n").splitlines() if line.strip()
    )


# ------------------------------------------------------------------- json ---
def extract_json(path):
    raw = extract_text(path)
    try:
        return json.dumps(json.loads(raw), indent=2)
    except Exception:
        return raw


# ------------------------------------------------------------- dispatcher ---
HANDLERS = {
    ".txt": extract_text,
    ".md": extract_text,
    ".markdown": extract_text,
    ".rst": extract_text,
    ".log": extract_text,
    ".docx": extract_docx,
    ".csv": extract_csv,
    ".tsv": extract_csv,
    ".pptx": extract_pptx,
    ".html": extract_html,
    ".htm": extract_html,
    ".json": extract_json,
}


def extract(path, args):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        return extract_pdf(path, parse_page_range(args.pages))
    if ext in (".xlsx", ".xlsm", ".xltx"):
        return extract_xlsx(path, args.sheet)
    handler = HANDLERS.get(ext)
    if handler:
        return handler(path)

    warn(f"unknown extension {ext!r}; trying markitdown, then plain text")
    try:
        from markitdown import MarkItDown

        return MarkItDown().convert(path).text_content
    except Exception:
        return extract_text(path)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("files", nargs="+")
    ap.add_argument("--sheet", help="only this sheet (xlsx)")
    ap.add_argument("--list-sheets", action="store_true", help="list sheets and exit")
    ap.add_argument("--pages", help="pdf page range, e.g. 1-4,7")
    args = ap.parse_args()

    for path in args.files:
        if not os.path.exists(path):
            warn(f"not found: {path}")
            continue

        if args.list_sheets:
            try:
                print(f"{path}: {list_sheets(path)}")
            except Exception as exc:
                warn(f"could not list sheets: {exc}")
            continue

        if len(args.files) > 1:
            print(f"\n===== {os.path.basename(path)} =====")
        text = extract(path, args)
        if not text.strip():
            warn(f"no text extracted from {path} - see references/input-handling.md")
        print(text)


if __name__ == "__main__":
    main()
