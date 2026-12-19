"""Quick check of the optional Ollama LLM for the copilot: python -m services.llm_check (exit code 0 = ready, 1 = not ready)."""
from __future__ import annotations

import sys
import time

import httpx

from config import get_settings
from services import copilot


def check() -> int:
    s = get_settings()
    if not copilot.llm_available():
        print(f"FAIL: Ollama is not answering at {s.ollama_url}/api/tags. Install Ollama, start it and run `ollama pull {s.ollama_model}`. The copilot keeps working with structured answers.")
        return 1
    try:
        names = [m.get("name") for m in httpx.get(f"{s.ollama_url}/api/tags", timeout=5).json().get("models", [])]
    except Exception:  # noqa: BLE001
        names = []
    if s.ollama_model not in names:
        print(f"FAIL: model {s.ollama_model} is not pulled (installed: {', '.join(n for n in names if n) or 'none'}). Run `ollama pull {s.ollama_model}`.")
        return 1
    t0 = time.time()
    try:
        out = copilot._ollama([{"role": "user", "content": "Reply with the single word: ready"}])
    except Exception as e:  # noqa: BLE001
        print(f"FAIL: chat call failed: {type(e).__name__}: {str(e)[:160]}")
        return 1
    dt = time.time() - t0
    slow = f" (slow: the first call loads the model; the app gives up after {s.ollama_timeout_s}s)" if dt > 20 else ""
    print(f"OK: {s.ollama_model} answered in {dt:.1f}s: {out.strip()[:80]!r}{slow}")
    return 0


if __name__ == "__main__":
    sys.exit(check())
