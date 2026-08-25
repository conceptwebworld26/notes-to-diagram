#!/usr/bin/env python3
"""Render Mermaid diagrams to images and bundle them into a PDF.

Usage:
    # render every .mmd in a folder to png, then build a combined pdf
    python3 render_export.py out/mermaid --formats png --pdf out/diagrams.pdf

    # several formats at once
    python3 render_export.py out/mermaid/flow.mmd --formats svg,png,jpg \
        --outdir out/images --pdf out/diagrams.pdf

    # bundle images that already exist, no rendering
    python3 render_export.py --pdf-only out/images --pdf out/diagrams.pdf

Rendering uses mermaid-cli (mmdc), which drives a headless Chrome. The
Chrome that ships with puppeteer is found automatically; set
PUPPETEER_EXECUTABLE_PATH to override. If no Chrome is available the
script says so and exits non-zero rather than writing empty files.

JPG is produced by converting the PNG (mmdc has no jpg target), so a jpg
request implies a png render.
"""

import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile

VALID = ("svg", "png", "jpg", "pdf")


def find_chrome():
    if os.environ.get("PUPPETEER_EXECUTABLE_PATH"):
        return os.environ["PUPPETEER_EXECUTABLE_PATH"]
    for base in (
        os.path.expanduser("~/.cache/puppeteer"),
        "/root/.cache/puppeteer",
        "/home/claude/.cache/puppeteer",
    ):
        for pattern in ("chrome/*/chrome-linux64/chrome", "chrome/*/chrome-linux/chrome"):
            hits = sorted(glob.glob(os.path.join(base, pattern)))
            if hits:
                return hits[-1]
    for name in ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable"):
        path = shutil.which(name)
        if path:
            return path
    return None


def ensure_toolchain():
    """Find mmdc + Chrome, bootstrapping them once if needed.

    Delegates to ensure_renderer.py, which caches the outcome so a blocked
    network costs one attempt rather than one per run.
    """
    here = os.path.dirname(os.path.abspath(__file__))
    boot = os.path.join(here, "ensure_renderer.py")
    if not os.path.exists(boot):
        return find_chrome(), shutil.which("mmdc")
    proc = subprocess.run(
        [sys.executable, boot], capture_output=True, text=True, timeout=1800
    )
    if proc.stderr:
        print(proc.stderr.rstrip(), file=sys.stderr)
    try:
        data = json.loads(proc.stdout)
    except Exception:
        return find_chrome(), shutil.which("mmdc")
    return data.get("chrome"), data.get("mmdc")


def puppeteer_config():
    """Headless Chrome needs these flags in most containers."""
    fd, path = tempfile.mkstemp(suffix=".json", prefix="pp-")
    with os.fdopen(fd, "w") as fh:
        json.dump(
            {"args": ["--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage"]}, fh
        )
    return path


def render_one(src, fmt, outdir, chrome, ppcfg, scale, background, mmdc="mmdc"):
    stem = os.path.splitext(os.path.basename(src))[0]
    out = os.path.join(outdir, f"{stem}.{fmt}")
    cmd = [
        mmdc, "-i", src, "-o", out,
        "-p", ppcfg, "-b", background, "-s", str(scale),
    ]
    env = dict(os.environ, PUPPETEER_EXECUTABLE_PATH=chrome)
    proc = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=300)
    if proc.returncode != 0 or not os.path.exists(out):
        tail = (proc.stderr or proc.stdout).strip().splitlines()
        raise RuntimeError(f"mmdc failed on {src}: {tail[-1] if tail else 'unknown error'}")
    return out


def png_to_jpg(png, outdir, quality=92):
    out = os.path.join(outdir, os.path.splitext(os.path.basename(png))[0] + ".jpg")
    try:
        from PIL import Image

        img = Image.open(png)
        if img.mode in ("RGBA", "LA", "P"):
            bg = Image.new("RGB", img.size, "white")
            img = img.convert("RGBA")
            bg.paste(img, mask=img.split()[-1])
            img = bg
        img.convert("RGB").save(out, "JPEG", quality=quality)
        return out
    except ImportError:
        if shutil.which("convert"):
            subprocess.run(
                ["convert", png, "-background", "white", "-flatten",
                 "-quality", str(quality), out],
                check=True, capture_output=True, timeout=120,
            )
            return out
    raise RuntimeError("need Pillow or ImageMagick to produce jpg")


def build_pdf(images, pdf_path, title=None):
    """One image per page, each page sized to its image."""
    images = [i for i in images if os.path.exists(i)]
    if not images:
        raise RuntimeError("no images to put in the pdf")
    os.makedirs(os.path.dirname(os.path.abspath(pdf_path)) or ".", exist_ok=True)

    try:
        from PIL import Image
        from reportlab.lib.utils import ImageReader
        from reportlab.pdfgen import canvas as pdfcanvas
    except ImportError:
        import img2pdf  # last resort: no captions

        with open(pdf_path, "wb") as fh:
            fh.write(img2pdf.convert([i for i in images if not i.endswith(".svg")]))
        return pdf_path

    margin = 36
    caption_h = 22
    c = pdfcanvas.Canvas(pdf_path)
    if title:
        c.setTitle(title)

    for path in images:
        if path.lower().endswith(".svg"):
            continue  # vector pages come from the png/jpg render instead
        img = Image.open(path)
        iw, ih = img.size
        # Cap page size so huge renders stay printable, keeping aspect ratio.
        max_w, max_h = 1400, 1900
        scale = min(max_w / iw, max_h / ih, 1.0)
        w, h = iw * scale, ih * scale
        c.setPageSize((w + margin * 2, h + margin * 2 + caption_h))
        c.drawImage(
            ImageReader(path), margin, margin + caption_h, width=w, height=h,
            preserveAspectRatio=True, anchor="sw", mask="auto",
        )
        c.setFont("Helvetica", 10)
        c.setFillGray(0.35)
        c.drawString(margin, margin, os.path.splitext(os.path.basename(path))[0])
        c.showPage()
    c.save()
    return pdf_path


def collect_sources(target):
    if os.path.isdir(target):
        out = []
        for ext in ("*.mmd", "*.mermaid"):
            out.extend(sorted(glob.glob(os.path.join(target, ext))))
        return out
    return [target]


def collect_images(target):
    out = []
    for ext in ("*.png", "*.jpg", "*.jpeg"):
        out.extend(sorted(glob.glob(os.path.join(target, ext))))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("target", nargs="?", help=".mmd file or folder of them")
    ap.add_argument("--formats", default="png", help="comma list: svg,png,jpg,pdf")
    ap.add_argument("--outdir", help="where images go (default: <target>/../images)")
    ap.add_argument("--pdf", help="also build a combined pdf at this path")
    ap.add_argument("--pdf-only", metavar="IMGDIR", help="skip rendering; bundle this folder")
    ap.add_argument("--scale", type=float, default=3, help="raster scale factor (default 3)")
    ap.add_argument("--background", default="white", help="background colour or 'transparent'")
    args = ap.parse_args()

    if args.pdf_only:
        if not args.pdf:
            sys.exit("--pdf-only needs --pdf <path>")
        images = collect_images(args.pdf_only)
        # Keep one raster per diagram when both png and jpg are present.
        best = {}
        for m in images:
            stem = os.path.splitext(os.path.basename(m))[0]
            if stem not in best or m.lower().endswith(".png"):
                best[stem] = m
        images = [best[k] for k in sorted(best)]
        print(f"bundling {len(images)} image(s)")
        print("wrote", build_pdf(images, args.pdf))
        return 0

    if not args.target:
        sys.exit("give a .mmd file or folder, or use --pdf-only")

    formats = [f.strip().lower() for f in args.formats.split(",") if f.strip()]
    bad = [f for f in formats if f not in VALID]
    if bad:
        sys.exit(f"unsupported format(s): {', '.join(bad)} (valid: {', '.join(VALID)})")

    sources = collect_sources(args.target)
    if not sources:
        sys.exit(f"no .mmd files found in {args.target}")

    outdir = args.outdir or os.path.join(
        os.path.dirname(os.path.abspath(args.target if os.path.isdir(args.target)
                                       else os.path.dirname(args.target))), "images"
    )
    os.makedirs(outdir, exist_ok=True)

    chrome, mmdc = ensure_toolchain()
    if not chrome or not mmdc:
        sys.exit(1)

    ppcfg = puppeteer_config()
    made = []
    needs_png = "png" in formats or "jpg" in formats

    try:
        for src in sources:
            targets = [f for f in formats if f != "jpg"]
            if needs_png and "png" not in targets:
                targets.append("png")
            for fmt in targets:
                try:
                    out = render_one(src, fmt, outdir, chrome, ppcfg, args.scale,
                                     args.background, mmdc)
                    made.append(out)
                    print(f"rendered {out}")
                except Exception as exc:
                    print(f"[render_export] {exc}", file=sys.stderr)
            if "jpg" in formats:
                png = os.path.join(outdir, os.path.splitext(os.path.basename(src))[0] + ".png")
                if os.path.exists(png):
                    jpg = png_to_jpg(png, outdir)
                    made.append(jpg)
                    print(f"rendered {jpg}")
                    if "png" not in formats:
                        os.remove(png)
                        made.remove(png)
    finally:
        os.unlink(ppcfg)

    if args.pdf:
        # One page per diagram: if both png and jpg were made, keep one.
        best = {}
        for m in made:
            if not m.lower().endswith((".png", ".jpg")):
                continue
            stem = os.path.splitext(os.path.basename(m))[0]
            if stem not in best or m.lower().endswith(".png"):
                best[stem] = m
        rasters = [best[k] for k in sorted(best)]
        if not rasters:
            print("[render_export] no raster images made, skipping pdf", file=sys.stderr)
        else:
            print("wrote", build_pdf(rasters, args.pdf, title="Diagrams"))

    return 0 if made else 1


if __name__ == "__main__":
    sys.exit(main())
