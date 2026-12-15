"""Minimal Fireworks client (standard library only).

Reads FIREWORKS_API_KEY from the environment or from the project's .env.
Never logs the key.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE = "https://api.fireworks.ai/inference/v1"
RUNE = "accounts/fireworks/models/rune"
GLM_FLASH = "accounts/fireworks/models/glm-5p3-flash"


def _key() -> str:
    k = os.environ.get("FIREWORKS_API_KEY", "").strip()
    if not k:
        env = Path(__file__).resolve().parents[2] / ".env"
        if env.exists():
            for line in env.read_text().splitlines():
                if line.startswith("FIREWORKS_API_KEY="):
                    k = line.split("=", 1)[1].strip().strip("'\"")
    if not k:
        raise RuntimeError("FIREWORKS_API_KEY not set (put it in .env)")
    return k


class FireworksError(RuntimeError):
    pass


def post(path: str, body: dict, retries: int = 3, timeout: int = 120) -> tuple[dict, float]:
    """POST JSON. Returns (response, seconds). Retries 429/5xx with backoff."""
    data = json.dumps(body).encode()
    for attempt in range(retries + 1):
        req = urllib.request.Request(BASE + path, data=data, method="POST", headers={
            "Content-Type": "application/json", "Authorization": f"Bearer {_key()}"})
        t = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read()), time.perf_counter() - t
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="replace")[:600]
            if e.code in (429, 500, 502, 503) and attempt < retries:
                time.sleep(2 ** attempt)
                continue
            raise FireworksError(f"HTTP {e.code} on {path}: {msg}") from None
    raise FireworksError("unreachable")


def chat(model: str, messages: list[dict], **kw) -> tuple[str, dict, float]:
    body = {"model": model, "messages": messages, **kw}
    r, secs = post("/chat/completions", body)
    return r["choices"][0]["message"].get("content") or "", r.get("usage", {}), secs


def rune(state: str, questions: dict, model: str = RUNE) -> tuple[dict, dict, float]:
    """Ask Rune typed questions about a text state. Returns (answers, usage, seconds)."""
    r, secs = post("/systemone", {"model": model, "state": state, "questions": questions})
    return r.get("answers", {}), r.get("usage", {}), secs
