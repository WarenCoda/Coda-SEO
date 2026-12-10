#!/usr/bin/env python3
"""
Apply the CODA SEO Crawler branding on top of LibreCrawl.

Safe to run any number of times. After pulling a LibreCrawl update, run:
    python3 branding/apply_brand.py
then review with `git diff` and commit.

Only the visible name and theme colours change. The LICENSE file (MIT,
Copyright Phiality) must stay, and the header keeps a "powered by LibreCrawl"
credit. The crawler's User-Agent is left as LibreCrawl on purpose: changing it
can get the crawler blocked by sites that allow-list known crawlers.
"""
import re
from pathlib import Path

NAME = "CODA SEO Crawler"

# Brand palette (from the CODA button style: white text on #EC474E)
PRIMARY = "#EC474E"
PRIMARY_LIGHT = "#F26B71"
PRIMARY_LIGHTER = "#F58A8F"
PRIMARY_TEXT_ON_DARK = "#F8A5A8"
PRIMARY_DARK = "#C9363D"
PRIMARY_RGB = "236, 71, 78"
PRIMARY_DARK_RGB = "201, 54, 61"

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"

# LibreCrawl's purple theme -> CODA red
COLOURS = [
    (r"#7c3aed\b", PRIMARY),
    (r"#8b5cf6\b", PRIMARY),
    (r"#a855f7\b", PRIMARY_LIGHT),
    (r"#c084fc\b", PRIMARY_LIGHTER),
    (r"#c4b5fd\b", PRIMARY_TEXT_ON_DARK),
    (r"#a78bfa\b", PRIMARY_TEXT_ON_DARK),
    (r"#667eea\b", PRIMARY),
    (r"#764ba2\b", PRIMARY_DARK),
    (r"rgba\(\s*124,\s*58,\s*237,", f"rgba({PRIMARY_RGB},"),
    (r"rgba\(\s*139,\s*92,\s*246,", f"rgba({PRIMARY_RGB},"),
    (r"rgba\(\s*168,\s*85,\s*247,", f"rgba({PRIMARY_RGB},"),
    (r"rgba\(\s*79,\s*70,\s*229,", f"rgba({PRIMARY_DARK_RGB},"),
    (r"rgba\(\s*167,\s*139,\s*250,", f"rgba({PRIMARY_RGB},"),
]

# Visible product name, only in places a person reads (not code, not User-Agent)
NAMES = [
    (r"<title>([^<]*?)LibreCrawl([^<]*)</title>", rf"<title>\g<1>{NAME}\g<2></title>"),
    (r'<h1 class="app-title">LibreCrawl</h1>', f'<h1 class="app-title">{NAME}</h1>'),
    (r"<h1>LibreCrawl</h1>", f"<h1>{NAME}</h1>"),
    (r"else 'LibreCrawl' \}\}", f"else '{NAME}' }}}}"),
    (r"look and feel of the LibreCrawl interface", f"look and feel of the {NAME} interface"),
]

CREDIT = '<span class="app-credit">powered by LibreCrawl</span>'
CREDIT_CSS = """
/* CODA branding (added by branding/apply_brand.py) */
.app-credit { display: block; font-size: 11px; color: #94a3b8; font-weight: 400; white-space: nowrap; margin-top: 2px; }
/* Logout as an outline button so it doesn't look like the red brand buttons */
.header-actions .btn-danger { background: transparent; color: #f87171; border: 1px solid rgba(248, 113, 113, 0.5); }
.header-actions .btn-danger:hover:not(:disabled) { background: rgba(248, 113, 113, 0.12); }
"""


def rewrite(path, fn):
    raw = path.read_bytes()
    crlf = b"\r\n" in raw
    text = raw.decode("utf-8").replace("\r\n", "\n")
    new = fn(text)
    if new != text:
        out = new.replace("\n", "\r\n") if crlf else new
        path.write_bytes(out.encode("utf-8"))
        return True
    return False


def recolour(text):
    for pattern, repl in COLOURS:
        text = re.sub(pattern, repl, text, flags=re.IGNORECASE)
    # The second .btn-primary rule (Load Crawl button) is blue: make it the brand colour
    text = re.sub(
        r"(\.btn-primary \{\s*background: )linear-gradient\(135deg, #3b82f6, #2563eb\);"
        r"(\s*color: #ffffff;\s*border: 1px solid )rgba\(59, 130, 246, 0\.3\);",
        rf"\g<1>{PRIMARY};\g<2>{PRIMARY};", text)
    text = re.sub(
        r"(\.btn-primary:hover:not\(:disabled\) \{\s*background: )linear-gradient\(135deg, #2563eb, #1d4ed8\);"
        r"(\s*transform: translateY\(-1px\);\s*box-shadow: 0 4px 12px )rgba\(59, 130, 246, 0\.4\);",
        rf"\g<1>{PRIMARY_DARK};\g<2>rgba({PRIMARY_RGB}, 0.4);", text)
    return text


def rename(text):
    for pattern, repl in NAMES:
        text = re.sub(pattern, repl, text)
    if 'class="app-title"' in text and "app-credit" not in text:
        text = re.sub(r'(<h1 class="app-title">[^<]*)</h1>', rf"\g<1>{CREDIT}</h1>", text, count=1)
    return text


def main():
    changed = []
    for path in sorted(WEB.rglob("*")):
        if path.suffix not in (".css", ".html", ".js") or "plugins" in path.parts:
            continue
        fn = (lambda t: rename(recolour(t))) if path.suffix == ".html" else recolour
        if rewrite(path, fn):
            changed.append(path.relative_to(ROOT))
    css = WEB / "static" / "css" / "styles.css"
    def add_css(t):
        t = re.sub(r"\n/\* CODA branding.*\Z", "", t, flags=re.S)  # replace any older version
        return t.rstrip("\n") + "\n" + CREDIT_CSS
    if rewrite(css, add_css):
        changed.append(css.relative_to(ROOT))
    print(f"{NAME} branding applied." if changed else "Branding already up to date.")
    for p in sorted(set(changed)):
        print("  changed", p)


if __name__ == "__main__":
    main()
