#!/usr/bin/env python3
"""Make sure the rendering toolchain exists, once, and remember the answer.

Rendering needs two things: mermaid-cli (`mmdc`) and a Chrome/Chromium
binary for it to drive. Neither is guaranteed in a Claude container. This
script finds them, tries to install what's missing, and caches the outcome
so a blocked network costs one attempt rather than one per run.

Usage:
    python3 ensure_renderer.py            # check, install if needed
    python3 ensure_renderer.py --status   # report only, never install
    python3 ensure_renderer.py --force    # ignore the cache and retry

Exit 0 if rendering is available, 1 if not. render_export.py calls this
automatically, so you rarely need to run it yourself.

Cache: ~/.cache/notes-to-diagram/renderer.json
Failures are cached for 6 hours; success is cached until the paths vanish.
"""

import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
import time

CACHE_DIR = os.path.expanduser("~/.cache/notes-to-diagram")
CACHE = os.path.join(CACHE_DIR, "renderer.json")
FAIL_TTL = 6 * 3600
NPM_PKG = "@mermaid-js/mermaid-cli"

CHROME_GLOBS = (
    "chrome/*/chrome-linux64/chrome",
    "chrome/*/chrome-linux/chrome",
    "chrome/*/chrome-mac*/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing",
    "chrome-headless-shell/*/chrome-headless-shell-linux64/chrome-headless-shell",
)
PUPPETEER_DIRS = (
    os.path.expanduser("~/.cache/puppeteer"),
    "/root/.cache/puppeteer",
    "/home/claude/.cache/puppeteer",
)
SYSTEM_CHROME = (
    "chromium", "chromium-browser", "google-chrome", "google-chrome-stable",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
)


def log(msg):
    print(f"[ensure_renderer] {msg}", file=sys.stderr)


def run(cmd, timeout=600):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except FileNotFoundError:
        return 127, f"{cmd[0]}: not found"
    except subprocess.TimeoutExpired:
        return 124, f"{cmd[0]}: timed out after {timeout}s"


def find_chrome():
    env = os.environ.get("PUPPETEER_EXECUTABLE_PATH")
    if env and os.path.exists(env):
        return env
    for base in PUPPETEER_DIRS:
        for pattern in CHROME_GLOBS:
            hits = sorted(glob.glob(os.path.join(base, pattern)))
            if hits:
                return hits[-1]
    for name in SYSTEM_CHROME:
        path = shutil.which(name) if not name.startswith("/") else (
            name if os.path.exists(name) else None
        )
        if path:
            return path
    return None


def find_mmdc():
    path = shutil.which("mmdc")
    if path:
        return path
    # npm global bin isn't always on PATH in a fresh shell.
    for cand in (
        os.path.expanduser("~/.npm-global/bin/mmdc"),
        "/usr/local/bin/mmdc",
        os.path.expanduser("~/node_modules/.bin/mmdc"),
    ):
        if os.path.exists(cand):
            return cand
    return None


def install_mmdc():
    if not shutil.which("npm"):
        return None, "npm is not installed, so mermaid-cli cannot be installed"
    log(f"installing {NPM_PKG} (this takes a minute)...")
    code, out = run(["npm", "install", "-g", NPM_PKG], timeout=900)
    if code != 0:
        hint = ""
        low = out.lower()
        if "eacces" in low or "permission denied" in low:
            hint = " (permission denied - try `npm config set prefix ~/.npm-global`)"
        elif "enotfound" in low or "etimedout" in low or "network" in low:
            hint = " (network appears blocked)"
        return None, f"npm install failed{hint}"
    return find_mmdc(), None


def install_chrome():
    """puppeteer's own downloader first; it matches the mmdc version."""
    if shutil.which("npx"):
        log("downloading Chrome via puppeteer...")
        code, out = run(["npx", "-y", "puppeteer", "browsers", "install", "chrome"], timeout=900)
        if code == 0:
            found = find_chrome()
            if found:
                return found, None
        low = out.lower()
        if "enotfound" in low or "etimedout" in low or "network" in low:
            return None, "Chrome download failed (network appears blocked)"

    # System package manager, if we have rights.
    if shutil.which("apt-get") and os.geteuid() == 0:
        log("trying apt-get install chromium...")
        run(["apt-get", "update"], timeout=300)
        for pkg in ("chromium", "chromium-browser"):
            code, _ = run(["apt-get", "install", "-y", pkg], timeout=900)
            if code == 0:
                found = find_chrome()
                if found:
                    return found, None
    return None, "no Chrome could be installed"


def read_cache():
    try:
        with open(CACHE, encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception:
        return None
    if data.get("ok"):
        # Trust a cached success only while the paths still exist.
        if os.path.exists(data.get("chrome", "")) and os.path.exists(data.get("mmdc", "")):
            return data
        return None
    if time.time() - data.get("ts", 0) < FAIL_TTL:
        return data
    return None


def write_cache(data):
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        data["ts"] = time.time()
        with open(CACHE, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
    except Exception as exc:
        log(f"could not write cache: {exc}")


def report(data):
    print(json.dumps({k: data.get(k) for k in ("ok", "mmdc", "chrome", "reason")}, indent=2))


ADVICE = """
Rendering to SVG/PNG/JPG is unavailable here, so image and PDF export will
be skipped. Everything else in this skill still works: extraction, linting,
the .mmd sources, the .drawio file and the Lucidchart bundle.

The .mmd files render natively in GitHub, GitLab, VS Code, Notion, Obsidian
and at https://mermaid.live - so nothing is lost, it just happens outside
this container.

To enable rendering where you do have network and permissions:
  npm install -g @mermaid-js/mermaid-cli
  npx puppeteer browsers install chrome
or install a system browser (apt-get install -y chromium) and point
PUPPETEER_EXECUTABLE_PATH at it.
""".strip()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--status", action="store_true", help="report only, never install")
    ap.add_argument("--force", action="store_true", help="ignore cache and retry")
    ap.add_argument("--quiet", action="store_true", help="suppress the advice block")
    args = ap.parse_args()

    if not args.force:
        cached = read_cache()
        if cached:
            report(cached)
            if not cached.get("ok") and not args.quiet:
                print(f"\n{ADVICE}", file=sys.stderr)
            return 0 if cached.get("ok") else 1

    mmdc = find_mmdc()
    chrome = find_chrome()

    if args.status:
        data = {"ok": bool(mmdc and chrome), "mmdc": mmdc, "chrome": chrome,
                "reason": None if (mmdc and chrome) else "not installed"}
        report(data)
        return 0 if data["ok"] else 1

    problems = []
    if not mmdc:
        mmdc, err = install_mmdc()
        if err:
            problems.append(err)
    if not chrome:
        chrome, err = install_chrome()
        if err:
            problems.append(err)

    ok = bool(mmdc and chrome)
    data = {
        "ok": ok,
        "mmdc": mmdc,
        "chrome": chrome,
        "reason": None if ok else "; ".join(problems) or "toolchain incomplete",
    }
    write_cache(data)
    report(data)

    if not ok and not args.quiet:
        print(f"\n{ADVICE}", file=sys.stderr)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
