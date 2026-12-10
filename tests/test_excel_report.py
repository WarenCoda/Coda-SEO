"""Checks for src/core/excel_report.py. Run: python -m pytest tests/test_excel_report.py
(or python tests/test_excel_report.py)."""
import os
import sys
from io import BytesIO

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from openpyxl import load_workbook

from src.core.excel_report import build_report

B = "https://shop.test"


def page(url, status=200, title="T", h1="H", meta="M", images=None):
    return {"url": url, "status_code": status, "content_type": "text/html", "is_internal": True,
            "title": title, "h1": h1, "meta_description": meta, "images": images or []}


def link(src, tgt, placement="body", internal=True, anchor="a"):
    return {"source_url": src, "target_url": tgt, "anchor_text": anchor,
            "is_internal": internal, "placement": placement}


def sheet(wb, name):
    rows = list(wb[name].iter_rows(values_only=True))
    return rows[0], rows[1:]


def build():
    urls = [
        page(B + "/"),
        page(B + "/a", title="Line one\n– Shop", meta=""),
        page(B + "/a/b", h1=""),
        page(B + "/orphan", meta=""),  # only in the sitemap
        page(B + "/missing", status=404),
        page(B + "/busy", status=429),
        page(B + "/img-page", images=[
            {"src": "data:image/png;base64,AAAA", "alt": "", "has_alt": False},
            {"src": B + "/x.jpg", "alt": "", "has_alt": False},
            {"src": B + "/y.jpg", "alt": "", "has_alt": True},
        ]),
    ]
    links = [
        link(B + "/", B + "/a"),
        link(B + "/a", B + "/a/b"),
        link(B + "/", B + "/img-page"),
        link(B + "/a", B + "/missing"),
        link(B + "/a", B + "/busy"),
        link(B + "/a/b", B + "/busy"),
        link(B + "/", "https://other.test/limited", internal=False),
    ]
    links[-1]["target_status"] = 429
    return load_workbook(BytesIO(build_report(urls, links, B)))


def test_429_is_not_a_broken_link():
    wb = build()
    _, broken = sheet(wb, "Pages with broken links")
    assert [r[2] for r in broken] == [B + "/missing"]
    _, ext = sheet(wb, "404s")
    assert ext == []
    _, limited = sheet(wb, "Rate Limited (429)")
    assert {(r[0], r[3], r[4]) for r in limited} == {
        (B + "/busy", "Internal", 2), ("https://other.test/limited", "External", 1)}
    summary = {r[0]: r for r in sheet(wb, "Summary")[1] if r and r[0]}
    assert summary["Pages Broken links"][3] == 1
    assert summary["Not Checked (Rate Limited)"][3] == 2


def test_data_uri_images_skipped():
    _, alts = sheet(build(), "Missing Alt Text")
    srcs = [r[2] for r in alts]
    assert not any(s.startswith("data:") for s in srcs)
    assert B + "/x.jpg" in srcs and B + "/y.jpg" in srcs


def test_click_depth_and_clean_titles():
    wb = build()
    _, meta = sheet(wb, "Meta Missing")
    by = {r[0]: r for r in meta}
    assert by[B + "/a"][4] == 1
    assert by[B + "/a"][1] == "Line one – Shop"
    # /missing (404) and /busy (429) weren't fetched as 200, so the crawl is incomplete
    assert by[B + "/orphan"][4] == "Not reached (crawl incomplete)"
    _, h1 = sheet(wb, "H1 Missing")
    assert h1[0][0] == B + "/a/b" and h1[0][4] == 2


def test_orphan_label_when_crawl_complete():
    urls = [page(B + "/"), page(B + "/a"), page(B + "/lost", meta="")]
    wb = load_workbook(BytesIO(build_report(urls, [link(B + "/", B + "/a")], B)))
    _, meta = sheet(wb, "Meta Missing")
    assert meta[0][0] == B + "/lost" and meta[0][4] == "Not linked (orphan)"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
