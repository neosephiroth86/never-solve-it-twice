"""Zero-dependency demo server: static UI + JSON API over the shared memory.

Run:  python3 server.py [port]     (default 8765)
Deploy: any static host can serve static/ alone (the page then runs the
same scenario in-browser); with this server, /api/demo executes the real
agent code against Meko MCP (MEKO_MCP_URL) or the local fallback.
"""
from __future__ import annotations

import json
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from agents import run_demo
from meko_client import MekoMCPClient

STATIC = Path(__file__).parent / "static"
CLIENT = MekoMCPClient()


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(STATIC), **kw)

    def _json(self, obj, code=200):
        body = json.dumps(obj, default=str).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/health":
            return self._json({"ok": True, "backend": CLIENT.backend,
                               "datapack": CLIENT.version()})
        if self.path == "/api/demo":
            return self._json(run_demo(MekoMCPClient()))
        if self.path == "/":
            self.path = "/index.html"
        return super().do_GET()

    def do_POST(self):
        if self.path not in ("/api/put", "/api/get", "/api/search", "/api/why"):
            return self._json({"error": "unknown endpoint"}, 404)
        length = int(self.headers.get("Content-Length", 0))
        try:
            data = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            return self._json({"error": "invalid json"}, 400)
        agent = str(data.get("agent", "demo"))[:40]
        if self.path == "/api/put":
            return self._json(CLIENT.put(agent, str(data["key"])[:120],
                                         data.get("value"),
                                         data.get("scope", "shared")))
        if self.path == "/api/get":
            return self._json({"record": CLIENT.get(
                agent, str(data["key"])[:120], data.get("scope", "shared"))})
        if self.path == "/api/search":
            return self._json({"hits": CLIENT.search(
                agent, str(data.get("query", ""))[:200])})
        return self._json({"trail": CLIENT.why(str(data["key"])[:120])})

    def log_message(self, *a):  # keep demo output clean
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    print(f"ContextCon demo on http://localhost:{port} backend={CLIENT.backend}")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
