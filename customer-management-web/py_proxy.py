import http.server
import os
import posixpath
import socketserver
import urllib.error
import urllib.request
from urllib.parse import urlsplit

PORT = int(os.environ.get("WEB_PORT", "3000"))
ODOO_URL = os.environ.get("ODOO_URL", "http://127.0.0.1:8069")
WEB_DIR = os.path.dirname(os.path.abspath(__file__))

BLOCKED_FILES = {"py_proxy.py", "proxy-server.js", "start.sh", "README.md"}
BLOCKED_EXTENSIONS = {".py", ".sh", ".md", ".env", ".bak"}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_PROXY_OPENER = urllib.request.build_opener(_NoRedirect)


class ProxyHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=WEB_DIR, **kwargs)

    def _is_blocked_static(self):
        raw_path = urlsplit(self.path).path
        norm = posixpath.normpath(raw_path).lstrip("/")
        if not norm or norm == ".":
            return False
        parts = [p for p in norm.split("/") if p]
        if any(p.startswith(".") or p == ".." for p in parts):
            return True
        if parts[0] in BLOCKED_FILES:
            return True
        _, ext = os.path.splitext(parts[-1].lower())
        return ext in BLOCKED_EXTENSIONS

    def _proxy(self):
        url = ODOO_URL + self.path
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length) if length > 0 else None
        skip_headers = {"host", "content-length"}
        if self.path.startswith(("/api/", "/chatbot/")):
            # Cô lập phiên Customer JWT (:3000) khỏi cookie session_id Admin Odoo (:8069) dùng chung localhost
            skip_headers.add("cookie")
        headers = {k: v for k, v in self.headers.items() if k.lower() not in skip_headers}
        headers["Host"] = urlsplit(ODOO_URL).netloc
        client_ip = self.client_address[0] if self.client_address else ""
        if client_ip:
            prev_xff = headers.get("X-Forwarded-For", "").strip()
            headers["X-Forwarded-For"] = f"{prev_xff}, {client_ip}" if prev_xff else client_ip
        req = urllib.request.Request(url, data=body, headers=headers, method=self.command)
        try:
            with _PROXY_OPENER.open(req, timeout=120) as resp:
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
            self.wfile.write(f'{{"success":false,"error":"Proxy error: {e}"}}'.encode("utf-8"))

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, Accept")
        self.end_headers()

    def do_GET(self):
        if self.path.startswith("/api/") or self.path.startswith("/chatbot/") or self.path.startswith("/mkt/"):
            return self._proxy()
        if self._is_blocked_static():
            self.send_error(403, "Forbidden")
            return
        return super().do_GET()

    def do_POST(self):
        if self.path.startswith("/api/") or self.path.startswith("/chatbot/") or self.path.startswith("/mkt/"):
            return self._proxy()
        self.send_error(405)

    def do_PUT(self):
        if self.path.startswith("/api/") or self.path.startswith("/chatbot/"):
            return self._proxy()
        self.send_error(405)

    def do_DELETE(self):
        if self.path.startswith("/api/") or self.path.startswith("/chatbot/"):
            return self._proxy()
        self.send_error(405)


class ReusableTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True


if __name__ == "__main__":
    with ReusableTCPServer(("0.0.0.0", PORT), ProxyHandler) as httpd:
        print(f"Serving customer-management-web on http://localhost:{PORT} -> {ODOO_URL}", flush=True)
        httpd.serve_forever()
