"""Image CDNs (ShortPixel etc.) serve an image only to requests that accept
images; "*/*" gets redirected to the origin file, which may be gone. The
crawler must check <img> links like a browser so it doesn't report 404s no
visitor sees. Run: python tests/test_image_accept.py"""
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class Site(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body=b"", ctype="text/html", headers=None):
        self.send_response(code)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        if self.path == "/":
            self._send(200, b'<html><head><title>Home</title></head><body><h1>Home</h1>'
                            b'<img src="/cdn/photo.png" alt="p"><img src="/really-gone.png" alt="g">'
                            b'</body></html>')
        elif self.path == "/cdn/photo.png":
            # CDN: optimised copy for image requests, origin redirect otherwise
            if "image/" in (self.headers.get("Accept") or ""):
                self._send(200, b"\x89PNG", "image/png")
            else:
                self._send(307, headers={"Location": "/origin/photo.png"})
        else:
            self._send(404, b"nope")


def test_cdn_image_checked_like_a_browser():
    from src.crawler import WebCrawler

    server = ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}/"
    try:
        crawler = WebCrawler()
        crawler.update_config({"delay": 0, "max_depth": 2, "max_urls": 20, "respect_robots": False})
        crawler.start_crawl(base)
        deadline = time.time() + 60
        while crawler.is_running and time.time() < deadline:
            time.sleep(0.3)
        status = {l["target_url"]: l.get("target_status") for l in crawler.link_manager.all_links}
    finally:
        server.shutdown()
    assert status.get(base + "cdn/photo.png") == 200, status
    assert status.get(base + "really-gone.png") == 404, status  # real 404s still found


if __name__ == "__main__":
    test_cdn_image_checked_like_a_browser()
    print("ok test_cdn_image_checked_like_a_browser")
