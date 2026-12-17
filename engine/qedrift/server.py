"""Tiny HTTP server: serves the web game and the engine API (standard library only).

POST /api/level   body {"log": {...PlayLog fields...}} or {} for the first level
                  -> {"level": rows, "proof": {...}, "plan": {...}, "source": ..., "drafts": [...]}
POST /api/check   body {"level": [rows]} -> {"valid", "status", "proof", "features"}
Run: uv run python -m qedrift.server [port]
"""
from __future__ import annotations

import json
import os
import threading
import time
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

# Spending guard: every /api/level with a log costs ~9 model calls.
PER_IP_PER_MIN = int(os.environ.get("QD_PER_IP_PER_MIN", "12"))
DAILY_MODEL_LEVELS = int(os.environ.get("QD_DAILY_MODEL_LEVELS", "2000"))   # ~$1/day worst case
_hits: dict[str, list[float]] = {}
_day = {"date": "", "count": 0}
_lock = threading.Lock()


def allow(ip: str) -> bool:
    now = time.time()
    with _lock:
        q = [t for t in _hits.get(ip, []) if now - t < 60]
        if len(q) >= PER_IP_PER_MIN:
            _hits[ip] = q
            return False
        q.append(now)
        _hits[ip] = q
        if len(_hits) > 5000:
            _hits.clear()
    return True


def model_budget_left() -> bool:
    today = time.strftime("%Y-%m-%d", time.gmtime())
    with _lock:
        if _day["date"] != today:
            _day.update(date=today, count=0)
        if _day["count"] >= DAILY_MODEL_LEVELS:
            return False
        _day["count"] += 1
    return True
_rng = random.Random()


def _fallback(plan: Plan) -> dict:
    rows, lab = sample_for(_rng, plan.difficulty, plan.focus)
    res = solve(parse(rows))
    return {"level": rows, "proof": {"moves": res.moves, "pushes": res.pushes},
            "features": lab, "source": "solver-generator"}


def handle_level(body: dict) -> dict:
    raw = body.get("log")
    player = str(body.get("player") or "default")[:40]
    if not raw:
        plan = Plan("easy", "keeping crates out of corners", "first level", {})
        out = make_level(plan, n=0, player=player)       # pool level: instant, proven, on target
        if out.get("level"):
            return {k: out[k] for k in ("plan", "level", "proof", "features", "reward", "on_target", "source")}
        return {"plan": asdict(plan), **_fallback(plan)}
    keys = {f.name for f in fields(PlayLog)}
    log = PlayLog(**{k: v for k, v in raw.items() if k in keys})
    if not model_budget_left():
        # daily cap hit: still serve a proven level, just without the paid models
        plan = Plan(log.difficulty, "keeping crates out of corners", "daily model budget used: generator level", {})
        return {"plan": asdict(plan), **_fallback(plan)}
    plan = plan_next(log)
    out = make_level(plan, n=8, player=player)
    if out.get("level"):
        return out
    return {**out, **_fallback(plan)}


def handle_check(body: dict) -> dict:
    """Checker as a service: is this puzzle valid and solvable? How hard is it?
    Optional "game": lights | sudoku | maze | ladder | math (default: ice puzzle)."""
    game = body.get("game")
    if game in ("lights", "sudoku", "maze", "ladder"):
        from .games_engine import GAMES
        c = GAMES[game].check(body.get("level"))
        return {"valid": c.valid, "error": c.error, **c.features()} if c.valid else {"valid": False, "error": c.error}
    if game == "math":
        from .mathq import check as mcheck
        c = mcheck(str(body.get("level") or ""))
        return {"valid": c.valid, "error": c.error, **c.features()} if c.valid else {"valid": False, "error": c.error}
    rows = body.get("level")
    if isinstance(rows, str):
        rows = rows.strip("\n").split("\n")
    if not isinstance(rows, list) or not rows:
        return {"valid": False, "error": "send {\"level\": [rows...]}"}
    try:
        lv = parse(rows)
    except Exception as e:
        return {"valid": False, "error": str(e)}
    res = solve(lv, limit=200_000)
    out = {"valid": True, "status": res.status, "explored": res.explored}
    if res.solved:
        out.update(proof={"moves": res.moves, "pushes": res.pushes}, features=label(lv, res))
    return out


def handle_math(body: dict) -> dict:
    """Next Quick Math round for a player. Body: {"log": {...MathLog...}} or {} for the first round.
    Optional "config": {"max_number": 20 | 100 | 1000} makes a variant of the game."""
    from .math_engine import next_round
    raw = body.get("log") or None
    config = body.get("config")
    if raw and not model_budget_left():
        return {**next_round(raw, n=0, config=config), "note": "daily model budget used: generator questions"}
    return next_round(raw, config=config)


def handle_next(body: dict) -> dict:
    """One endpoint for every game: {"game": "lights"|"sudoku"|"maze"|"ladder", "log": {...}} or {}."""
    game = body.get("game")
    if game == "ice":
        return handle_level(body)
    if game == "math":
        return handle_math(body)
    from .games_engine import next_puzzle
    kw = {}
    if "n" in body:
        kw["n"] = max(0, min(20, int(body["n"])))
    if "k" in body:
        kw["k"] = max(1, min(5, int(body["k"])))
    return next_puzzle(game, body.get("log") or None, config=body.get("config"), **kw)


ROUTES = {"/api/level": handle_level, "/api/check": handle_check, "/api/math": handle_math, "/api/next": handle_next}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(WEB), **kw)

    def do_GET(self):
        if self.path.split("?")[0] == "/api/games":
            from .games_engine import game_info
            raw = json.dumps({"games": game_info()}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        super().do_GET()

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw_body = self.rfile.read(min(n, 20_000))
        route = ROUTES.get(self.path)
        if route is None:
            return self.send_error(404)
        ip = (self.headers.get("X-Forwarded-For") or self.client_address[0]).split(",")[0].strip()
        if not allow(ip):
            return self.send_error(429, "Too many requests, slow down")
        try:
            body = json.loads(raw_body or b"{}")
            data, code = route(body), 200
        except Exception as e:  # report, never crash the server
            data, code = {"error": type(e).__name__, "detail": str(e)[:300]}, 500
        raw = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, fmt, *args):
        if "/api/" in str(args[0] if args else "") or "429" in str(args):
            super().log_message(fmt, *args)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8787
    host = os.environ.get("HOST", "0.0.0.0" if os.environ.get("PORT") else "127.0.0.1")
    print(f"Qedrift on http://{host}:{port}")
    ThreadingHTTPServer((host, port), Handler).serve_forever()
