"""Tiny HTTP server: serves the web game and the engine API (standard library only).

POST /api/level   body {"log": {...PlayLog fields...}} or {} for the first level
                  -> {"level": rows, "proof": {...}, "plan": {...}, "source": ..., ...}
Run: uv run python -m qedrift.server [port]
"""
from __future__ import annotations

import json
import random
import sys
from dataclasses import asdict, fields
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .engine import make_level
from .generate import label, sample_for
from .level import parse
from .reader import Plan, PlayLog, plan_next
from .solver import solve

WEB = Path(__file__).resolve().parents[2] / "web"
_rng = random.Random()


def _fallback(plan: Plan) -> dict:
    rows, lab = sample_for(_rng, plan.difficulty, plan.focus)
    res = solve(parse(rows))
    return {"level": rows, "proof": {"moves": res.moves, "pushes": res.pushes},
            "features": lab, "source": "solver-generator"}


def handle_level(body: dict) -> dict:
    raw = body.get("log")
    if not raw:
        plan = Plan("easy", "keeping crates out of corners", "first level", {})
        return {"plan": asdict(plan), **_fallback(plan)}
    keys = {f.name for f in fields(PlayLog)}
    log = PlayLog(**{k: v for k, v in raw.items() if k in keys})
    plan = plan_next(log)
    out = make_level(plan, n=8)
    if out.get("level"):
        return {**out, "source": "trained-model"}
    return {**out, **_fallback(plan)}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(WEB), **kw)

    def do_POST(self):
        if self.path != "/api/level":
            return self.send_error(404)
        try:
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(min(n, 20_000)) or b"{}")
            data, code = handle_level(body), 200
        except Exception as e:  # report, never crash the server
            data, code = {"error": type(e).__name__, "detail": str(e)[:300]}, 500
        raw = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, fmt, *args):
        if "/api/" in (args[0] if args else ""):
            super().log_message(fmt, *args)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8787
    print(f"Qedrift on http://localhost:{port}")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
