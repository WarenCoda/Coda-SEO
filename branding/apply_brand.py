#!/usr/bin/env python3
"""
Apply the CODA SEO Crawler branding on top of LibreCrawl.

Safe to run any number of times. After pulling a LibreCrawl update, run:
    python3 branding/apply_brand.py
then review with `git diff` and commit.

The theme follows marketingforindustry.com: deep navy backgrounds, cyan
buttons with navy text, CODA red as a small accent, Space Grotesk uppercase
headings and Poppins body text.

The LICENSE file (MIT, Copyright Phiality) must stay, and the header keeps a
"powered by LibreCrawl" credit. The crawler's User-Agent is left as
LibreCrawl on purpose: changing it can get the crawler blocked by sites that
allow-list known crawlers.
"""
import re
from pathlib import Path

NAME = "CODA SEO Crawler"

# Palette from marketingforindustry.com (its Elementor global colours)
NAVY = "#051C2C"
NAVY_2 = "#0A2A40"
NAVY_3 = "#123850"
NAVY_LINE = "#2A4A5F"
CYAN = "#00FFFF"
CYAN_2 = "#01E7E7"
CYAN_SOFT = "#7FFFFF"
TEAL = "#008C91"
CYAN_RGB = "0, 255, 255"
TEAL_RGB = "0, 140, 145"
RED = "#EC474E"
FONTS_URL = ("https://fonts.googleapis.com/css2?family=Poppins:wght@300;400;500;600;700"
             "&family=Space+Grotesk:wght@300;400;500;700&display=swap")

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"

# Accent colours (LibreCrawl's purple, and the earlier CODA red pass) -> cyan;
# LibreCrawl's slate-blue dark theme -> navy; Inter -> Poppins.
COLOURS = [
    (r"#(?:7c3aed|8b5cf6|667eea|EC474E)\b", CYAN),
    (r"#(?:a855f7|F26B71)\b", CYAN_2),
    (r"#(?:c084fc|c4b5fd|a78bfa|F58A8F|F8A5A8)\b", CYAN_SOFT),
    (r"#(?:764ba2|C9363D)\b", TEAL),
    (r"rgba\(\s*(?:124,\s*58,\s*237|139,\s*92,\s*246|168,\s*85,\s*247|167,\s*139,\s*250"
     r"|236,\s*71,\s*78|102,\s*126,\s*234),", f"rgba({CYAN_RGB},"),
    (r"rgba\(\s*(?:79,\s*70,\s*229|201,\s*54,\s*61),", f"rgba({TEAL_RGB},"),
    (r"#1a1d29\b", NAVY),
    (r"#252943\b", NAVY_2),
    (r"#3a4063\b", NAVY_3),
    (r"#475569\b", NAVY_LINE),
    (r"rgba\(\s*37,\s*41,\s*67,", "rgba(5, 28, 44,"),
    (r"rgba\(\s*42,\s*47,\s*74,", "rgba(10, 42, 64,"),
    (r"rgba\(\s*15,\s*23,\s*42,", "rgba(3, 20, 32,"),
    (r"https://fonts\.googleapis\.com/css2\?family=Inter:[^\"']+", FONTS_URL),
    (r"'Inter',", "'Poppins',"),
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

# The red "coda" wordmark from marketingforindustry.com, shown before the product name
LOGO_URL = "https://marketingforindustry.com/wp-content/uploads/2025/04/Clip-path-group.svg"
LOGO = f'<img class="coda-logo" src="{LOGO_URL}" alt="Coda">'

# Appended to the end of styles.css so it wins over the rules above it.
THEME_CSS = f"""
/* CODA branding (added by branding/apply_brand.py) */
body, button, input, select, textarea {{ font-family: 'Poppins', -apple-system, BlinkMacSystemFont, sans-serif; }}
.app-title {{ font-family: 'Space Grotesk', sans-serif; font-weight: 400; text-transform: uppercase; letter-spacing: 0.04em; }}
.app-title::after {{ display: none; }}
.app-title {{ display: flex; align-items: center; gap: 14px; flex-wrap: wrap; }}
.app-title .coda-logo {{ height: 26px; width: auto; display: block; }}
.app-title .app-name {{ padding-left: 14px; border-left: 1px solid {RED}; line-height: 1.1; white-space: nowrap; }}
.app-title .app-credit {{ flex-basis: 100%; margin-top: 0; }}
.app-credit {{ display: block; font-family: 'Poppins', sans-serif; font-size: 11px; color: #9B9B98; font-weight: 400;
  text-transform: none; letter-spacing: 0; white-space: nowrap; margin-top: 2px; }}
.header {{ background: rgba(5, 28, 44, 0.98); border-bottom: 1px solid {NAVY_LINE}; }}
.btn {{ border-radius: 2px; }}
.btn-primary, .compare-btn-primary, .mode-btn.active {{ background: {CYAN}; color: {NAVY}; border: 1px solid {CYAN}; font-weight: 500; }}
.btn-primary:hover:not(:disabled), .compare-btn-primary:hover {{ background: {CYAN_2}; color: {NAVY};
  box-shadow: 0 4px 12px rgba({CYAN_RGB}, 0.25); }}
.progress-fill {{ background: linear-gradient(90deg, {TEAL}, {CYAN}); }}
/* Logout as an outline button so it doesn't look like the primary buttons */
.header-actions .btn-danger {{ background: transparent; color: #f87171; border: 1px solid rgba(248, 113, 113, 0.5); }}
.header-actions .btn-danger:hover:not(:disabled) {{ background: rgba(248, 113, 113, 0.12); }}
"""

# Login / register / verification pages: navy page, white card, cyan button.
AUTH_CSS = f"""<style id="coda-theme">
    body {{ background: {NAVY}; font-family: 'Poppins', sans-serif; }}
    .login-container, .register-container, .container {{ border-radius: 4px; border-top: 4px solid {RED}; }}
    .logo .coda-logo {{ height: 40px; width: auto; display: block; margin: 0 auto 14px; }}
    .logo h1, h1 {{ font-family: 'Space Grotesk', sans-serif; font-weight: 400; text-transform: uppercase; color: {NAVY}; }}
    .btn, .button {{ background: {CYAN}; color: {NAVY}; border-radius: 2px; font-weight: 500; font-family: 'Poppins', sans-serif; }}
    .btn:hover, .button:hover {{ background: {CYAN_2}; box-shadow: 0 8px 16px rgba({CYAN_RGB}, 0.25); }}
    .btn-guest {{ background: transparent; color: {NAVY}; border: 1px solid {NAVY}; }}
    .btn-guest:hover {{ background: rgba(5, 28, 44, 0.06); box-shadow: none; }}
    a, .register-link a, .login-link a {{ color: {TEAL}; }}
    input[type="text"]:focus, input[type="password"]:focus, input[type="email"]:focus {{ border-color: {TEAL}; box-shadow: 0 0 0 3px rgba({TEAL_RGB}, 0.15); }}
</style>
"""
AUTH_PAGES = {"login.html", "register.html", "verification_result.html"}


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
    # The second .btn-primary rule (Load Crawl button) is blue upstream
    text = re.sub(
        r"(\.btn-primary \{\s*background: )linear-gradient\(135deg, #3b82f6, #2563eb\);"
        r"(\s*color: #ffffff;\s*border: 1px solid )rgba\(59, 130, 246, 0\.3\);",
        rf"\g<1>{CYAN};\g<2>{CYAN};", text)
    text = re.sub(
        r"(\.btn-primary:hover:not\(:disabled\) \{\s*background: )linear-gradient\(135deg, #2563eb, #1d4ed8\);"
        r"(\s*transform: translateY\(-1px\);\s*box-shadow: 0 4px 12px )rgba\(59, 130, 246, 0\.4\);",
        rf"\g<1>{TEAL};\g<2>rgba({CYAN_RGB}, 0.4);", text)
    for pattern, repl in COLOURS:
        text = re.sub(pattern, repl, text, flags=re.IGNORECASE)
    return text


def rename(text):
    for pattern, repl in NAMES:
        text = re.sub(pattern, repl, text)
    if 'class="app-title"' in text and "app-credit" not in text:
        text = re.sub(r'(<h1 class="app-title">[^<]*)</h1>', rf"\g<1>{CREDIT}</h1>", text, count=1)
    if "coda-logo" not in text:
        # Header: logo, then "SEO Crawler" (the logo already says coda)
        text = text.replace(f'<h1 class="app-title">{NAME}',
                            f'<h1 class="app-title">{LOGO}<span class="app-name">SEO Crawler</span>', 1)
        # Login / register cards
        text = re.sub(rf'(<div class="logo">\s*)<h1>{NAME}</h1>',
                      rf'\g<1>{LOGO}\n            <h1>SEO Crawler</h1>', text, count=1)
    return text


def auth_theme(text):
    text = re.sub(r'<style id="coda-theme">.*?</style>\n', "", text, flags=re.S)
    return text.replace("</head>", AUTH_CSS + "</head>", 1)


CSS = WEB / "static" / "css" / "styles.css"


def themed_css(text):
    # Drop any older theme block first so its red accent isn't recoloured
    text = re.sub(r"\n/\* CODA branding.*\Z", "", text, flags=re.S)
    return recolour(text).rstrip("\n") + "\n" + THEME_CSS


def main():
    changed = []
    for path in sorted(WEB.rglob("*")):
        if path.suffix not in (".css", ".html", ".js") or "plugins" in path.parts:
            continue
        if path.suffix == ".html":
            fn = lambda t, p=path: (auth_theme if p.name in AUTH_PAGES else str)(rename(recolour(t)))
        elif path == CSS:
            fn = themed_css
        else:
            fn = recolour
        if rewrite(path, fn):
            changed.append(path.relative_to(ROOT))
    print(f"{NAME} branding applied." if changed else "Branding already up to date.")
    for p in sorted(set(changed)):
        print("  changed", p)


if __name__ == "__main__":
    main()
