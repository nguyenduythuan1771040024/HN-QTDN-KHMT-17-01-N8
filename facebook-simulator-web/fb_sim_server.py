"""Standalone Mock Facebook Web Platform (:3002) for testing Odoo 20 Facebook Ads & Auto-Post 2-way sync."""
import http.server
import os
import socketserver
import urllib.error
import urllib.request
from urllib.parse import urlsplit

PORT = int(os.environ.get("FB_SIM_PORT", "3002"))
ODOO_URL = os.environ.get("ODOO_URL", "http://127.0.0.1:8069")
SIM_DIR = os.path.dirname(os.path.abspath(__file__))


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


class FbSimHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=SIM_DIR, **kwargs)

    def _proxy(self):
        url = ODOO_URL + self.path
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length) if length > 0 else None
        headers = {k: v for k, v in self.headers.items() if k.lower() not in ("host", "content-length")}
        headers["Host"] = urlsplit(ODOO_URL).netloc
        req = urllib.request.Request(url, data=body, headers=headers, method=self.command)
        try:
            with _OPENER.open(req, timeout=30) as resp:
                data = resp.read()
                self.send_response(resp.status)
                for k, v in resp.getheaders():
                    if k.lower() not in ("transfer-encoding", "connection", "access-control-allow-origin"):
                        self.send_header(k, v)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                self.wfile.write(data)
        except urllib.error.HTTPError as e:
            data = e.read()
            self.send_response(e.code)
            for k, v in e.headers.items():
                if k.lower() not in ("transfer-encoding", "connection", "access-control-allow-origin"):
                    self.send_header(k, v)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(data)
        except Exception as e:
            self.send_response(502)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(f'{{"ok":false,"error":"Proxy error: {e}"}}'.encode("utf-8"))

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Hub-Signature-256")
        self.end_headers()

    def do_GET(self):
        if self.path.startswith("/mkt/") or self.path.startswith("/api/"):
            return self._proxy()
        return super().do_GET()

    def do_POST(self):
        if self.path.startswith("/mkt/") or self.path.startswith("/api/"):
            return self._proxy()
        self.send_error(405)

    def log_message(self, format, *args):
        pass


class ReusableTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True


if __name__ == "__main__":
    with ReusableTCPServer(("0.0.0.0", PORT), FbSimHandler) as httpd:
        print(f"Serving Mock Facebook Simulator on http://localhost:{PORT} -> {ODOO_URL}", flush=True)
        httpd.serve_forever()
