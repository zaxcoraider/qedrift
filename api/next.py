"""Vercel serverless function: POST /api/next -> next proven puzzle for any game ({"game": ..., "log": ...})."""
import json
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))

from qedrift.server import allow, handle_next  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def _json(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        ip = (self.headers.get("x-forwarded-for") or "?").split(",")[0].strip()
        if not allow(ip):
            return self._json(429, {"error": "too many requests, try again in a minute"})
        try:
            n = int(self.headers.get("content-length") or 0)
            raw = self.rfile.read(min(n, 100_000)) or b"{}"
            body = json.loads(raw)
            if not isinstance(body, dict):
                raise ValueError("body must be a JSON object")
        except Exception as e:
            return self._json(400, {"error": f"bad JSON: {e}"})
        try:
            out = handle_next(body)
        except Exception as e:  # never leak a stack trace to the browser
            return self._json(500, {"error": str(e)[:200]})
        return self._json(200, out)

    def do_GET(self):
        return self._json(405, {"error": "use POST"})
