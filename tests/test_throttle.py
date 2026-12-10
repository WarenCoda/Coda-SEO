"""429 back-off: unit checks for src/core/throttle.py plus a real crawl against a
local server that throttles. Run: python tests/test_throttle.py"""
import os
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.core.throttle import Throttle, parse_retry_after, retry_delay, MAX_RETRY_WAIT


def test_parse_retry_after():
    assert parse_retry_after("3") == 3.0
    assert parse_retry_after(None) is None
    assert parse_retry_after("soon") is None
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    assert parse_retry_after(format_datetime(now + timedelta(seconds=7), usegmt=True), now) == 7.0
    assert parse_retry_after(format_datetime(now - timedelta(seconds=7), usegmt=True), now) == 0.0


def test_retry_delay():
    assert retry_delay(0, "5") == 5.0
    assert retry_delay(0, "3600") == MAX_RETRY_WAIT
    assert 1.5 <= retry_delay(0) <= 2.5
    assert 6 <= retry_delay(2) <= 10


def test_throttle_brake_and_ease():
    t = Throttle()
    assert t.gap == 0
    assert t.throttled() == 1.0
    assert t.throttled() == 2.0
    for _ in range(5):
        t.throttled()
    assert t.gap == 5.0  # capped
    for _ in range(10):
        t.ok()
    assert t.gap == 2.5
    for _ in range(40):
        t.ok()
    assert t.gap == 0.0


# ---------------------------------------------------------------- live crawl
HITS = {}


class Site(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body=b"", headers=None):
        self.send_response(code)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        HITS[self.path] = HITS.get(self.path, 0) + 1
        page = lambda t: f"<html><head><title>{t}</title></head><body><h1>{t}</h1>".encode()
        if self.path == "/":
            self._send(200, page("Home") + b'<a href="/busy">b</a> <a href="/blocked">c</a> '
                                         b'<a href="/fine">f</a></body></html>')
        elif self.path == "/busy":
            # throttled twice, then fine
            if HITS[self.path] <= 2:
                self._send(429, b"slow down", {"Retry-After": "1"})
            else:
                self._send(200, page("Busy") + b"</body></html>")
        elif self.path == "/blocked":
            self._send(429, b"slow down", {"Retry-After": "0"})
        elif self.path == "/fine":
            self._send(200, page("Fine") + b"</body></html>")
        else:
            self._send(404, b"nope")


def test_crawl_retries_429():
    from src.crawler import WebCrawler

    server = ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}/"
    try:
        crawler = WebCrawler()
        crawler.update_config({"delay": 0, "max_depth": 3, "max_urls": 50,
                               "respect_robots": False, "concurrency": 3})
        crawler.start_crawl(base)
        deadline = time.time() + 180
        while crawler.is_running and time.time() < deadline:
            time.sleep(0.5)
        assert not crawler.is_running, "crawl did not finish in time"
        took = time.time() - (deadline - 180)
        status = {r["url"].rstrip("/"): r["status_code"] for r in crawler.crawl_results}
    finally:
        server.shutdown()

    b = base.rstrip("/")
    assert status.get(b + "/busy") == 200, status          # recovered after 2 x 429
    assert status.get(b + "/blocked") == 429, status       # gave up, still reported as 429
    assert status.get(b + "/fine") == 200, status
    assert HITS["/blocked"] >= 1 + WebCrawler.MAX_429_RETRIES_INTERNAL, HITS
    assert crawler.throttle.events >= 2
    print(f"   crawl took {took:.0f}s, {crawler.throttle.events} x 429 handled")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
