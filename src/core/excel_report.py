"""
Screaming Frog-style Excel crawl report.

Tabs: Summary | 404s | Pages with broken links | H1 Missing | Meta Missing |
      Missing Alt Text | Server Errors | Rate Limited (429)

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
from collections import Counter
from http import HTTPStatus
from io import BytesIO
from urllib.parse import urlparse

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Alignment, Font, PatternFill

LINK_COLUMNS = ["Type", "From", "To", "Anchor Text", "Alt Text", "Status Code",
                "Status", "Link Position", "Redirect Chain"]
LINK_WIDTHS = [11, 60, 60, 30, 20, 11, 16, 13, 40]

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
def add_sheet(wb, title, headers, rows, widths=None):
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
    for r in rows:
        ws.append(list(r))
        n += 1
    ws.auto_filter.ref = f"A1:{_col(len(headers))}{n + 1}"
    return n


def _col(i):
    s = ""
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


# ------------------------------------------------------------------ build
def build_report(urls, links, base_url="", crawl_date=None, source=""):
    """Build the workbook and return it as .xlsx bytes."""
    links = links or []
    base = base_url or (urls[0]["url"] if urls else "")
    site = host(base)
    crawl_date = crawl_date or dt.date.today()

    by_url = {u["url"]: u for u in urls}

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
    for l in links:
        code = target_status(l)
        if code == RATE_LIMITED:
            tgt = l.get("target_url", "")
            rec = limited.setdefault(tgt, [link_internal(l), 0, l.get("source_url", "")])
            rec[1] += 1
            continue
        if not isinstance(code, int) or not 400 <= code < 500:
            continue
        tgt = l.get("target_url", "")
        is_img = l.get("placement") == "image"
        row = ("Image" if is_img else "Hyperlink", l.get("source_url", ""), tgt,
               "" if is_img else (l.get("anchor_text") or ""),
               (l.get("anchor_text") or "") if is_img else (l.get("anchor_alt") or ""),
               code, status_text(code),
               (l.get("placement") or "").title(),
               redirect_chain(by_url.get(tgt, {})))
        (int_rows if link_internal(l) else ext_rows)[row[:5] + (row[7],)] = row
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

    def page_row(u):
        return (u["url"], clean(u.get("title")), u.get("indexability") or "",
                u.get("indexability_status") or "", depth_of(u))
    page_cols = ["URL", "Title", "Indexability", "Indexability Status", "Crawl Depth"]
    page_w = [80, 50, 14, 22, 11]
    no_h1 = sorted((page_row(u) for u in ok_pages if not (u.get("h1") or "").strip()))
    no_meta = sorted((page_row(u) for u in ok_pages if not (u.get("meta_description") or "").strip()))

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
                                         status_text(code) if code is not None else "")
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
        if code == 0 or (isinstance(code, int) and code >= 500):
            errs.append((u["url"], code, status_text(code),
                         "Internal" if u.get("is_internal") else "External",
                         u.get("content_type") or "", inlink_count[u["url"]],
                         inlink_sample.get(u["url"], ""), u.get("error") or ""))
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
        ((u, RATE_LIMITED, status_text(RATE_LIMITED), "Internal" if rec[0] else "External",
          rec[1], rec[2]) for u, rec in limited.items()),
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
        ("Missing Alt Text", "issue", "Low", len(alt_missing_imgs), pct(len(alt_missing_imgs)),
         "Images with no alt attribute. Count = unique images; the tab lists every page they appear on.",
         f"{len(alt_rows)} page/image rows. Also listed: {len(alt_empty_imgs)} images with "
         'empty alt="" (fine if decorative).'),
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

    wb = Workbook(write_only=True)
    ws = wb.create_sheet("Summary")
    head = ["Issue Name", "Issue Type", "Issue Priority", crawl_date.strftime("%d %b %Y"),
            "% of Total", "Description", "Notes"]
    cells = []
    for h in head:
        c = WriteOnlyCell(ws, value=h)
        c.font, c.fill = HEADER_FONT, HEADER_FILL
        cells.append(c)
    for i, w in enumerate([22, 11, 13, 13, 11, 70, 70], start=1):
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

    add_sheet(wb, "404s", LINK_COLUMNS, ext, LINK_WIDTHS)
    add_sheet(wb, "Pages with broken links", LINK_COLUMNS, internal, LINK_WIDTHS)
    add_sheet(wb, "H1 Missing", page_cols, no_h1, page_w)
    add_sheet(wb, "Meta Missing", page_cols, no_meta, page_w)
    add_sheet(wb, "Missing Alt Text",
              ["Type", "From", "To", "Alt Issue", "Image Status Code", "Image Status"],
              alts, [8, 70, 70, 26, 12, 14])
    add_sheet(wb, "Server Errors",
              ["URL", "Status Code", "Status", "Internal/External", "Content Type",
               "Inlinks", "Example Linking Page", "Error"],
              errs, [70, 11, 22, 16, 16, 9, 60, 30])
    add_sheet(wb, "Rate Limited (429)",
              ["URL", "Status Code", "Status", "Internal/External", "Inlinks",
               "Example Linking Page"],
              lim_rows, [70, 11, 18, 16, 9, 70])

    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
