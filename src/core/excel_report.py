"""
Screaming Frog-style Excel crawl report.

Tabs: Action Plan | Summary | 404s | Pages with broken links | H1 Missing | Meta Missing |
      Missing Alt Text | Server Errors | Rate Limited (429)

  Action Plan             one row per fix, biggest wins first (a broken menu
                          link is one fix, however many pages show it)
  404s                    links to EXTERNAL URLs that returned 4xx (not 429)
  Pages with broken links links to INTERNAL URLs that returned 4xx (not 429)
  H1 / Meta Missing       internal HTML pages that returned 200 only;
                          Crawl Depth = clicks from the start URL
  Missing Alt Text        <img> with no alt attribute (first) or alt="" (after),
                          data: URIs skipped
  Server Errors           5xx / no-response URLs with inlink counts
  Rate Limited (429)      URLs the site throttled: unchecked, not broken
"""
import datetime as dt
import re
from collections import Counter
from http import HTTPStatus
from io import BytesIO
from urllib.parse import urlparse

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Alignment, Font, PatternFill

from src.core import report_advice as advice

LINK_COLUMNS = ["Type", "From", "To", "Anchor Text", "Alt Text", "Status Code",
                "Status", "Link Position", "Redirect Chain", "What to do"]
LINK_WIDTHS = [11, 60, 60, 30, 20, 11, 34, 13, 30, 90]

RATE_LIMITED = 429

HEADER_FONT = Font(bold=True, color="FFFFFF")
HEADER_FILL = PatternFill("solid", fgColor="EC474E")


# ---------------------------------------------------------------- helpers
def status_text(code):
    special = {0: "No Response", None: "Not Crawled", 999: "Blocked (999)"}
    if code in special:
        return special[code]
    try:
        return HTTPStatus(int(code)).phrase
    except (ValueError, TypeError):
        return ""


def host(url):
    h = urlparse(url or "").netloc.lower()
    return h[4:] if h.startswith("www.") else h


def is_html(u):
    return "html" in (u.get("content_type") or "").lower()


def is_internal_page(u):
    return bool(u.get("is_internal")) and not u.get("link_check_only")


def clean(text):
    """Collapse line breaks and runs of spaces (some themes put newlines in titles)."""
    return " ".join((text or "").split())


def redirect_chain(u):
    hops = u.get("redirects") or []
    return " -> ".join(f"{h.get('status_code')} {h.get('url')}" for h in hops)


# ------------------------------------------------------------ sheet writer
def add_sheet(wb, title, headers, rows, widths=None, wrap_last=False):
    ws = wb.create_sheet(title)
    ws.freeze_panes = "A2"
    for i, w in enumerate(widths or [], start=1):
        ws.column_dimensions[_col(i)].width = w
    head = []
    for h in headers:
        c = WriteOnlyCell(ws, value=h)
        c.font, c.fill = HEADER_FONT, HEADER_FILL
        head.append(c)
    ws.append(head)
    n = 0
    wrap = Alignment(wrap_text=True, vertical="top")
    for r in rows:
        r = list(r)
        if wrap_last and r:
            c = WriteOnlyCell(ws, value=r[-1])
            c.alignment = wrap
            r[-1] = c
        ws.append(r)
        n += 1
    ws.auto_filter.ref = f"A1:{_col(len(headers))}{n + 1}"
    return n


def _col(i):
    s = ""
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


# ------------------------------------------------------------ action plan
PLAN_COLUMNS = ["Priority", "Issue", "What", "Where", "Pages Affected", "What to do", "Details Tab"]
PLAN_WIDTHS = [12, 30, 60, 34, 10, 90, 22]
PRIORITY_ORDER = {"Read first": 0, "High": 1, "Medium": 2, "Low": 3, "Info": 4}
MAX_LINK_ROWS = 50


def n_of(n, word):
    return f"{n} {word}" + ("" if n == 1 else "s")


def build_action_plan(platform, groups, errs, no_h1, no_meta, ok_pages, alt_missing_imgs,
                      alt_empty_imgs, lim_internal, unchecked, not_linked, crawl_complete):
    """One row per fix, most valuable first.

    A broken link in the menu or footer shows on every page but is fixed once,
    so links are grouped by destination and sitewide ones go to the top.
    """
    plan = []
    if lim_internal:
        plan.append(("Read first", "Crawl incomplete", f"{n_of(len(lim_internal), 'URL')} on this site "
                     "not checked because the site throttled the crawler (429).",
                     "", len(lim_internal), advice.how_to_fix(platform, "Not Checked (Rate Limited)") +
                     " Until then, the counts in this report are lower than the real totals.",
                     "Rate Limited (429)"))

    # broken internal links, grouped by destination
    names = {"navigation": "Main menu", "footer": "Footer", "image": "Image", "body": "Page content"}
    internal = []
    for (tgt, code, is_int), g in groups.items():
        if not is_int:
            continue
        pos, n = g["positions"], len(g["sources"])
        sitewide = [names[p] for p in ("navigation", "footer") if pos.get(p)]
        if sitewide:
            where_txt = " + ".join(sitewide) + " (fix once)"
            primary = "navigation" if pos.get("navigation") else "footer"
        elif pos.get("image") and not pos.get("body"):
            where_txt, primary = f"Image on {n_of(n, 'page')}", "image"
        else:
            where_txt, primary = f"Page content on {n_of(n, 'page')}", "body"
        internal.append((bool(sitewide), n, ("High", f"Broken link ({code})", tgt, where_txt, n,
                         advice.link_action(platform, primary, True, code, tgt),
                         "Pages with broken links")))
    # A language section (/zh-hans/, /de/ ...) with many dead links is one
    # problem - usually a translated menu pointing at untranslated pages.
    by_lang = {}
    for item in internal:
        seg = urlparse(item[2][2]).path.strip("/").split("/", 1)[0].lower()
        if re.fullmatch(r"[a-z]{2}(-[a-z]{2,4})?", seg):
            by_lang.setdefault(seg, []).append(item)
    for seg, items in by_lang.items():
        if len(items) <= 5:
            continue
        for item in items:
            internal.remove(item)
        n = len({s for (tgt, code, is_int), g in groups.items() if is_int and
                 urlparse(tgt).path.strip("/").split("/", 1)[0].lower() == seg for s in g["sources"]})
        internal.append((True, n, ("High", f"{len(items)} broken links in the /{seg}/ language section",
                         f"e.g. {items[0][2][2]}", "Translated menus/pages", n,
                         advice.language_section_action(platform, seg), "Pages with broken links")))
    internal.sort(key=lambda x: (not x[0], -x[1], x[2][2]))
    plan += [r for _, _, r in internal[:MAX_LINK_ROWS]]
    if len(internal) > MAX_LINK_ROWS:
        rest = internal[MAX_LINK_ROWS:]
        plan.append(("High", "More broken links", f"{len(rest)} more broken destinations",
                     "", sum(x[1] for x in rest), "Same fixes as above - see the tab.",
                     "Pages with broken links"))

    # internal server errors
    for e in [e for e in errs if e[3] == "Internal"][:20]:
        plan.append(("High", f"Server error ({e[1]})", e[0], f"Linked from {e[5]} place(s)", e[5],
                     e[8], "Server Errors"))

    # broken external links (not just crawler blocks)
    ext = [(tgt, code, g) for (tgt, code, is_int), g in groups.items() if not is_int]
    real_ext = [x for x in ext if x[1] not in advice.BOT_BLOCK]
    # Many dead files on one external host (an image CDN, a moved site) share
    # one cause: list them as one fix instead of one row each.
    by_host = {}
    for x in real_ext:
        by_host.setdefault(host(x[0]), []).append(x)
    ext_plan = []
    for h, items in by_host.items():
        sources = {s for _, _, g in items for s in g["sources"]}
        if len(items) > 3:
            imgs = sum(1 for _, _, g in items if g["positions"].get("image"))
            kind = "images" if imgs > len(items) / 2 else "links"
            codes = ", ".join(str(c) for c in sorted({c for _, c, _ in items}))
            ext_plan.append((len(sources), ("Medium", f"{len(items)} broken {kind} on {h} ({codes})",
                             f"e.g. {items[0][0]}", f"{n_of(len(sources), 'page')}", len(sources),
                             f"All on one external host, so probably one cause. If {h} serves your "
                             "own files (an image CDN or optimisation plugin), clear/regenerate its "
                             "cache or re-upload the originals; if that site moved, update the links. "
                             "Then re-crawl. Full list on the tab.", "404s")))
            continue
        for tgt, code, g in items:
            primary = max(g["positions"], key=g["positions"].get) if g["positions"] else "body"
            n = len(g["sources"])
            ext_plan.append((n, ("Medium", f"Broken external link ({code})", tgt,
                             f"{names.get(primary, 'Page content')} on {n_of(n, 'page')}", n,
                             advice.link_action(platform, primary, False, code, tgt), "404s")))
    ext_plan.sort(key=lambda x: -x[0])
    plan += [r for _, r in ext_plan[:30]]
    blocked = [x for x in ext if x[1] in advice.BOT_BLOCK]
    if blocked:
        plan.append(("Info", "External links refused the crawler",
                     f"{n_of(len(blocked), 'external URL')} answered 401/403/429/999",
                     "", len({s for x in blocked for s in x[2]["sources"]}),
                     "Usually the other site blocking crawlers (LinkedIn, Royal Mail etc.). Spot-check "
                     "a few in your browser; only fix the ones that don't load.", "404s"))

    # old / test pages: hide rather than fix
    disposable = sorted({u["url"] for u in ok_pages if advice.disposable_reason(u["url"])})
    if disposable:
        sample = ", ".join(u.rsplit("/", 1)[-1] or u for u in disposable[:8])
        more = f" and {len(disposable) - 8} more" if len(disposable) > 8 else ""
        plan.append(("Medium", "Old, test or campaign pages", f"{sample}{more}", "", len(disposable),
                     "These look out of date or not meant for the public. Check with the site owner; "
                     f"hide/unpublish the ones that aren't needed ({advice.where(platform, 'hide')}) "
                     "instead of writing headings and descriptions for them.",
                     "Meta Missing / H1 Missing"))
    skip = set(disposable)
    archives = sorted({r[0] for r in no_meta + no_h1 if advice.archive_kind(r[0]) and r[0] not in skip})
    if archives:
        kinds = Counter(advice.archive_kind(u) for u in archives)
        what = ", ".join(f"{n} {k}" for k, n in kinds.most_common())
        plan.append(("Medium", "Archive/listing pages without meta or H1", what, "", len(archives),
                     advice.archive_action(platform), "Meta Missing / H1 Missing"))
        skip |= set(archives)

    n_h1 = len([r for r in no_h1 if r[0] not in skip])
    if n_h1:
        plan.append(("Medium", "Missing H1 heading", f"{n_of(n_h1, 'page')} with no main heading", "", n_h1,
                     advice.how_to_fix(platform, "H1 Missing"), "H1 Missing"))
    n_meta = len([r for r in no_meta if r[0] not in skip])
    if n_meta:
        plan.append(("Medium", "Missing meta description", f"{n_of(n_meta, 'page')} with no "
                     "description for Google to show", "", n_meta, advice.how_to_fix(platform, "Meta Missing"),
                     "Meta Missing"))
    if alt_missing_imgs:
        plan.append(("Low", "Images without alt text", f"{n_of(len(alt_missing_imgs), 'image')} with no alt attribute",
                     "", None, advice.how_to_fix(platform, "Missing Alt Text"), "Missing Alt Text"))
    if alt_empty_imgs:
        plan.append(("Low", "Images with empty alt text", f"{n_of(len(alt_empty_imgs), 'image')} with alt=\"\"",
                     "", None, "Fine for decorative images (icons, backgrounds, dividers). Go through the "
                     "tab and add alt text to any that show a product, person, chart or text: "
                     f"{advice.where(platform, 'alt')}.", "Missing Alt Text"))
    if crawl_complete and not_linked:
        plan.append(("Low", "Pages not linked from anywhere", f"{n_of(len(not_linked), 'page')} only in "
                     "the sitemap", "", len(not_linked),
                     "Link to the ones that matter from a menu, collection or related page (Google "
                     "treats unlinked pages as unimportant). Hide the ones nobody needs.",
                     "H1/Meta tabs: Crawl Depth"))
    if not plan:
        plan.append(("Info", "No issues found", "", "", None, "Nothing to fix in the checks this report runs.", ""))
    plan.sort(key=lambda r: PRIORITY_ORDER.get(r[0], 9))
    return plan


def add_plan_sheet(wb, rows):
    ws = wb.create_sheet("Action Plan")
    ws.freeze_panes = "A2"
    for i, w in enumerate(PLAN_WIDTHS, start=1):
        ws.column_dimensions[_col(i)].width = w
    head = []
    for h in PLAN_COLUMNS:
        c = WriteOnlyCell(ws, value=h)
        c.font, c.fill = HEADER_FONT, HEADER_FILL
        head.append(c)
    ws.append(head)
    wrap = Alignment(wrap_text=True, vertical="top")
    fills = {"Read first": "FDE2E3", "High": "FDE2E3", "Medium": "FFF4D6", "Low": "E6F7F7", "Info": "F0F0F0"}
    for r in rows:
        cells = []
        for i, v in enumerate(r):
            c = WriteOnlyCell(ws, value=v)
            c.alignment = wrap
            if i == 0:
                c.font = Font(bold=True)
                c.fill = PatternFill("solid", fgColor=fills.get(v, "FFFFFF"))
            cells.append(c)
        ws.append(cells)
    ws.auto_filter.ref = f"A1:{_col(len(PLAN_COLUMNS))}{len(rows) + 1}"


# ------------------------------------------------------------------ build
def build_report(urls, links, base_url="", crawl_date=None, source=""):
    """Build the workbook and return it as .xlsx bytes."""
    links = links or []
    base = base_url or (urls[0]["url"] if urls else "")
    site = host(base)
    crawl_date = crawl_date or dt.date.today()

    by_url = {u["url"]: u for u in urls}
    platform = advice.detect_platform(urls)

    def target_status(link):
        u = by_url.get(link.get("target_url"))
        if u is not None and u.get("status_code") is not None:
            return u["status_code"]
        return link.get("target_status")

    def link_internal(link):
        if link.get("is_internal") is not None:
            return bool(link["is_internal"])
        return host(link.get("target_url")) == site

    # ---- broken links (4xx), split internal / external, de-duplicated.
    # 429 Too Many Requests means the site throttled the crawler: the target
    # was never checked, so it goes in its own "rate limited" list instead.
    ext_rows, int_rows = {}, {}
    limited = {}  # target url -> [internal?, inlink count, example source]
    groups = {}   # (target, code, internal) -> {"sources": set, "positions": Counter}
    for l in links:
        code = target_status(l)
        if code == RATE_LIMITED:
            tgt = l.get("target_url", "")
            rec = limited.setdefault(tgt, [link_internal(l), 0, l.get("source_url", "")])
            rec[1] += 1
            continue
        if not isinstance(code, int) or not (400 <= code < 500 or code == 999):
            continue
        tgt = l.get("target_url", "")
        placement = l.get("placement") or ""
        is_img = placement == "image"
        internal_link = link_internal(l)
        row = ("Image" if is_img else "Hyperlink", l.get("source_url", ""), tgt,
               "" if is_img else (l.get("anchor_text") or ""),
               (l.get("anchor_text") or "") if is_img else (l.get("anchor_alt") or ""),
               code, advice.plain_status(code, status_text(code)),
               placement.title(),
               redirect_chain(by_url.get(tgt, {})),
               advice.link_action(platform, placement, internal_link, code, tgt))
        (int_rows if internal_link else ext_rows)[row[:5] + (row[7],)] = row
        g = groups.setdefault((tgt, code, internal_link), {"sources": set(), "positions": Counter()})
        g["sources"].add(l.get("source_url", ""))
        g["positions"][placement] += 1
    sort_key = lambda r: (r[2], r[1])
    ext = sorted(ext_rows.values(), key=sort_key)
    internal = sorted(int_rows.values(), key=sort_key)

    # ---- page-level checks: internal HTML 200 pages only
    pages = [u for u in urls if is_internal_page(u) and is_html(u)]
    ok_pages = [u for u in pages if u.get("status_code") == 200]
    unchecked = [u for u in pages if u.get("status_code") != 200]

    # ---- click depth: fewest link clicks from the start URL (what Screaming
    # Frog calls Crawl Depth). The crawler's own depth is 0 for every URL it
    # took from the sitemap, so it is recomputed here from the hyperlinks.
    def key(u):
        return (u or "").split("#")[0].rstrip("/")
    graph = {}
    for l in links:
        if l.get("placement") != "image" and link_internal(l):
            graph.setdefault(key(l.get("source_url")), set()).add(key(l.get("target_url")))
    click_depth = {key(base): 0}
    frontier = [key(base)]
    while frontier:
        nxt = []
        for src in frontier:
            for tgt in graph.get(src, ()):
                if tgt not in click_depth:
                    click_depth[tgt] = click_depth[src] + 1
                    nxt.append(tgt)
        frontier = nxt
    # If some internal pages were never fetched (429s, errors), their outgoing
    # links are unknown, so "no link found" doesn't prove a page is an orphan.
    crawl_complete = not unchecked
    NOT_LINKED = "Not linked (orphan)" if crawl_complete else "Not reached (crawl incomplete)"

    def depth_of(u):
        return click_depth.get(key(u["url"]), NOT_LINKED)
    not_linked = [u for u in ok_pages if depth_of(u) == NOT_LINKED]

    def page_row(u, issue):
        return (u["url"], clean(u.get("title")), u.get("indexability") or "",
                u.get("indexability_status") or "", depth_of(u),
                advice.page_action(platform, issue, u["url"]))
    page_cols = ["URL", "Title", "Indexability", "Indexability Status", "Crawl Depth", "What to do"]
    page_w = [70, 45, 14, 22, 14, 90]
    no_h1 = sorted(page_row(u, "h1") for u in ok_pages if not (u.get("h1") or "").strip())
    no_meta = sorted(page_row(u, "meta") for u in ok_pages
                     if not (u.get("meta_description") or "").strip())

    # ---- images without alt text
    alt_rows = {}
    for u in ok_pages:
        for img in u.get("images") or []:
            src = img.get("src") or ""
            # data: URIs are inline placeholders / tracking pixels, not real
            # images (Screaming Frog skips them too)
            if not src or src.startswith("data:"):
                continue
            if not img.get("has_alt"):
                issue = "No alt attribute"
            elif not (img.get("alt") or "").strip():
                issue = 'Empty alt="" (decorative?)'
            else:
                continue
            code = by_url.get(src, {}).get("status_code")
            alt_rows[(u["url"], src)] = ("Image", u["url"], src, issue, code,
                                         status_text(code) if code is not None else "",
                                         advice.alt_action(platform, issue, src))
    alts = sorted(alt_rows.values(), key=lambda r: (r[3] != "No alt attribute", r[2], r[1]))
    alt_missing_imgs = {r[2] for r in alts if r[3] == "No alt attribute"}
    alt_empty_imgs = {r[2] for r in alts if r[3] != "No alt attribute"}

    # ---- server errors / no response
    inlink_count = Counter()
    inlink_sample = {}
    for l in links:
        t = l.get("target_url")
        inlink_count[t] += 1
        inlink_sample.setdefault(t, l.get("source_url"))
    errs = []
    for u in urls:
        code = u.get("status_code")
        if code == 0 or (isinstance(code, int) and code >= 500 and code != 999):
            errs.append((u["url"], code, advice.plain_status(code, status_text(code)),
                         "Internal" if u.get("is_internal") else "External",
                         u.get("content_type") or "", inlink_count[u["url"]],
                         inlink_sample.get(u["url"], ""), u.get("error") or "",
                         advice.server_error_action(code, bool(u.get("is_internal")))))
    errs.sort(key=lambda r: (r[3] != "Internal", -r[5], r[0]))

    # ---- summary
    total = len(urls)
    def pct(n):
        return round(n / total, 4) if total else 0

    def breakdown(rows, idx=5):
        c = Counter()
        for code, tgt in {(r[idx], r[2]) for r in rows}:
            c[code] += 1
        return ", ".join(f"{n} x {k}" for k, n in sorted(c.items()))

    lim_rows = sorted(
        ((u, RATE_LIMITED, advice.plain_status(RATE_LIMITED), "Internal" if rec[0] else "External",
          rec[1], rec[2], "Not broken - re-crawl more slowly to check it.")
         for u, rec in limited.items()),
        key=lambda r: (r[3] != "Internal", -r[4], r[0]))
    lim_internal = [r for r in lim_rows if r[3] == "Internal"]

    ext_targets = {r[2] for r in ext}
    int_targets = {r[2] for r in internal}
    int_sources = {r[1] for r in internal}
    status_counts = Counter(u.get("status_code") for u in urls)
    n5xx = sum(n for k, n in status_counts.items() if isinstance(k, int) and k >= 500 and k != 999)

    summary_rows = [
        ("404s", "issue", "Low", len(ext_targets), pct(len(ext_targets)),
         "External links that return a 4xx error. 403 often means the other site blocks "
         "crawlers rather than the page being missing - check before fixing.",
         f"Unique broken URLs: {breakdown(ext)}. {len(ext)} link rows."),
        ("Pages Broken links", "issue", "High", len(int_targets), pct(len(int_targets)),
         "Internal links pointing to pages on this site that return a 4xx error.",
         f"{len(int_targets)} broken destinations ({breakdown(internal)}) linked from "
         f"{len(int_sources)} pages; {len(internal)} link rows."),
        ("H1 Missing", "issue", "Low", len(no_h1), pct(len(no_h1)),
         "HTML pages (status 200) with no H1 heading.", ""),
        ("Meta Missing", "issue", "Low", len(no_meta), pct(len(no_meta)),
         "HTML pages (status 200) with no meta description.", ""),
        ("Missing Alt Text", "issue", "Low", len(alt_missing_imgs | alt_empty_imgs),
         pct(len(alt_missing_imgs | alt_empty_imgs)),
         "Images with no alt text (no alt attribute, or alt=\"\"). Count = unique images, "
         "counted the same way as Screaming Frog; the tab lists every page they appear on.",
         f"{len(alt_missing_imgs)} with no alt attribute (fix these), {len(alt_empty_imgs)} with "
         f'empty alt="" (fine if decorative). {len(alt_rows)} page/image rows.'),
        ("Server Errors", "issue", "High", n5xx, pct(n5xx),
         "URLs that returned 5xx. Many 503s at once usually means the server or firewall "
         "throttled the crawler - re-crawl more slowly before treating them as real.",
         f"{status_counts.get(0, 0)} URLs gave no response; "
         f"{status_counts.get(999, 0)} returned 999 (LinkedIn bot blocking)."),
        ("Not Checked (Rate Limited)", "warning", "High" if lim_internal else "Low",
         len(limited), pct(len(limited)),
         "URLs the site answered with 429 Too Many Requests: it throttled the crawler, so "
         "these were NOT checked and are not counted as broken. Re-crawl with Concurrent "
         "Requests = 1 and a Crawl Delay of 2+ seconds to check them.",
         f"{len(lim_internal)} internal, {len(limited) - len(lim_internal)} external. "
         "While many internal URLs are rate limited, the other tabs are incomplete."),
    ]

    summary_rows = [r + (advice.how_to_fix(platform, r[0]),) for r in summary_rows]

    wb = Workbook(write_only=True)
    add_plan_sheet(wb, build_action_plan(
        platform, groups, errs, no_h1, no_meta, ok_pages, alt_missing_imgs, alt_empty_imgs,
        lim_internal, unchecked, not_linked, crawl_complete))
    ws = wb.create_sheet("Summary")
    head = ["Issue Name", "Issue Type", "Issue Priority", crawl_date.strftime("%d %b %Y"),
            "% of Total", "Description", "Notes", "How To Fix"]
    cells = []
    for h in head:
        c = WriteOnlyCell(ws, value=h)
        c.font, c.fill = HEADER_FONT, HEADER_FILL
        cells.append(c)
    for i, w in enumerate([22, 11, 13, 13, 11, 60, 50, 80], start=1):
        ws.column_dimensions[_col(i)].width = w
    ws.append(cells)
    wrap = Alignment(wrap_text=True, vertical="top")
    for r in summary_rows:
        row = []
        for i, v in enumerate(r):
            c = WriteOnlyCell(ws, value=v)
            c.alignment = wrap
            if i == 4:
                c.number_format = "0.00%"
            row.append(c)
        ws.append(row)
    ws.append([])
    info = [
        ("Site", base),
        ("Crawl date", crawl_date.isoformat()),
        ("Source", source or "LibreCrawl"),
        ("Platform (for fix steps)", {"shopify": "Shopify", "wordpress": "WordPress"}.get(platform, "Not detected - generic steps")),
        ("URLs crawled", total),
        ("Internal HTML pages", len(pages)),
        ("  of which 200 OK (checked for H1/meta/alt)", len(ok_pages)),
        ("  of which not 200 (not checked)", len(unchecked)),
        ("  200 OK pages not reached by any link", len(not_linked)),
        ("Crawl Depth", "Clicks from the start URL. " + (
            "'Not linked (orphan)' = no page on the site links to it (found via the sitemap only)."
            if crawl_complete else
            "'Not reached (crawl incomplete)' = no crawled page links to it, but some pages "
            "were not crawled, so it may still be linked from one of those.")),
        ("Status codes", ", ".join(f"{k}: {n}" for k, n in sorted(status_counts.items(),
                                                              key=lambda x: (x[0] is None, x[0] or 0)))),
        ("Report generated", dt.datetime.now().strftime("%Y-%m-%d %H:%M")),
    ]
    for k, v in info:
        c = WriteOnlyCell(ws, value=k)
        c.font = Font(bold=True)
        ws.append([c, None, None, v])

    add_sheet(wb, "404s", LINK_COLUMNS, ext, LINK_WIDTHS, wrap_last=True)
    add_sheet(wb, "Pages with broken links", LINK_COLUMNS, internal, LINK_WIDTHS, wrap_last=True)
    add_sheet(wb, "H1 Missing", page_cols, no_h1, page_w, wrap_last=True)
    add_sheet(wb, "Meta Missing", page_cols, no_meta, page_w, wrap_last=True)
    add_sheet(wb, "Missing Alt Text",
              ["Type", "From", "To", "Alt Issue", "Image Status Code", "Image Status", "What to do"],
              alts, [8, 60, 60, 26, 12, 14, 80], wrap_last=True)
    add_sheet(wb, "Server Errors",
              ["URL", "Status Code", "Status", "Internal/External", "Content Type",
               "Inlinks", "Example Linking Page", "Error", "What to do"],
              errs, [60, 11, 34, 16, 16, 9, 50, 30, 80], wrap_last=True)
    add_sheet(wb, "Rate Limited (429)",
              ["URL", "Status Code", "Status", "Internal/External", "Inlinks",
               "Example Linking Page", "What to do"],
              lim_rows, [60, 11, 34, 16, 9, 60, 45], wrap_last=True)

    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
