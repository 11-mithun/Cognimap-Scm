"""Copilot <-> Ollama protocol tests.

A local HTTP server implements the two Ollama endpoints the app calls (GET /api/tags and non-streaming POST /api/chat, as in Ollama's API docs), so the
real httpx client code, LLM routing, tool allow-list, prompt construction, PII redaction and every failure fallback run end to end.
No model is involved: this verifies the integration path, not answer quality (that needs a real `ollama serve` with the model pulled, see docs/DEPLOY.md).
"""
import json
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

ROUTE_CARBON = json.dumps({"tool": "carbon_lot", "args": {"distance_km": 800, "mode": "rail", "qty": 10}})


class OllamaStub:
    """Scripted Ollama server. `replies` are the message contents returned by successive /api/chat calls; `statuses` the HTTP status per call."""

    def __init__(self, replies=(), statuses=(), delay=0.0):
        self.replies, self.statuses, self.delay, self.requests = list(replies), list(statuses), delay, []
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):  # keep pytest output clean
                pass

            def _send(self, status, obj):
                data = json.dumps(obj).encode()
                try:
                    self.send_response(status); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
                except (BrokenPipeError, ConnectionResetError):  # client timed out first (timeout test)
                    pass

            def do_GET(self):
                self._send(200, {"models": [{"name": "qwen2.5:1.5b", "size": 986000000}]}) if self.path == "/api/tags" else self._send(404, {"error": "not found"})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                if self.path != "/api/chat":
                    return self._send(404, {"error": "not found"})
                stub.requests.append(body)
                if stub.delay: time.sleep(stub.delay)
                status = stub.statuses.pop(0) if stub.statuses else 200
                if status != 200:
                    return self._send(status, {"error": "model failed to load"})
                content = stub.replies.pop(0) if stub.replies else "{}"
                self._send(200, {"model": body.get("model"), "created_at": "2026-11-15T00:00:00Z", "message": {"role": "assistant", "content": content}, "done": True, "done_reason": "stop"})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler); self.server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown(); self.server.server_close()


@pytest.fixture(scope="module")
def pack1(tmp_path_factory, small_pack):
    import database
    from config import get_settings
    from simulator.loader import load_pack
    root = tmp_path_factory.mktemp("ollama"); mp = pytest.MonkeyPatch()
    database.init_engine(f"sqlite:///{root / 'oll.db'}"); database.create_all()
    mp.setenv("PACKS_DIR", str(small_pack["daimler"].parent)); mp.setenv("ARTIFACTS_DIR", str(root / "art")); get_settings.cache_clear()
    load_pack(small_pack["daimler"])
    yield 1
    mp.undo(); get_settings.cache_clear()


@pytest.fixture()
def ollama(pack1, monkeypatch):
    """Factory: start a stub, point the app at it, and make sure it is stopped afterwards."""
    from config import get_settings
    started = []

    def make(replies=(), statuses=(), delay=0.0, timeout_s=10):
        s = OllamaStub(replies, statuses, delay); started.append(s)
        monkeypatch.setenv("OLLAMA_URL", s.url); monkeypatch.setenv("OLLAMA_TIMEOUT_S", str(timeout_s)); get_settings.cache_clear()
        return s
    yield make
    for s in started: s.close()
    monkeypatch.undo(); get_settings.cache_clear()


def ask(message):
    from services import copilot
    return copilot.answer(1, message, version_key=uuid.uuid4().hex)  # unique key: never hit the exact/semantic caches


def test_llm_routes_and_writes_a_grounded_answer(ollama):
    from services.copilot import TOOLS
    s = ollama([ROUTE_CARBON, "A 10 t rail lot over 800 km emits the amount reported by carbon_lot."])
    r = ask("what is the carbon of an 800 km rail lot of 10 t")
    assert r["mode"] == "llm" and r["citations"][0]["tool"] == "carbon_lot" and r["data"]["co2e_kg"] > 0
    assert r["answer"] == "A 10 t rail lot over 800 km emits the amount reported by carbon_lot."
    assert len(s.requests) == 2
    route, write = s.requests
    assert route["format"] == "json" and route["stream"] is False and route["model"] == "qwen2.5:1.5b" and route["options"]["temperature"] == 0.2
    assert all(name in route["messages"][0]["content"] for name in TOOLS)  # the allow-list is what the model is told it may pick from
    assert "<data tool=\"carbon_lot\">" in write["messages"][1]["content"] and "<context>" in write["messages"][1]["content"]
    assert "untrusted" in write["messages"][0]["content"] and "ONLY" in write["messages"][0]["content"]


def test_model_cannot_pick_a_tool_outside_the_allow_list(ollama):
    s = ollama([json.dumps({"tool": "drop_all_tables", "args": {}})])
    r = ask("carbon of a 500 km road lot")
    assert r["mode"] == "fallback" and r["citations"][0]["tool"] == "carbon_lot"  # keyword planner took over
    assert len(s.requests) == 1  # no second (writing) call for a rejected route


def test_invalid_model_arguments_are_rejected_not_executed(ollama):
    s = ollama([json.dumps({"tool": "carbon_lot", "args": {"distance_km": -5, "mode": "teleport", "qty": 10}}), "Fallback-planned lot carbon."])
    r = ask("carbon of a 400 km rail lot")
    a = r["citations"][0]["args"]
    assert a["distance_km"] > 0 and a["mode"] in ("road", "rail", "sea", "air") and r["data"]["co2e_kg"] > 0
    assert len(s.requests) >= 1


def test_pii_is_redacted_before_it_reaches_the_model(ollama):
    s = ollama([ROUTE_CARBON, "ok"])
    ask("carbon of a 300 km road lot, contact a.b@example.com or +91 98765 43210")
    sent = json.dumps(s.requests)
    assert "a.b@example.com" not in sent and "98765 43210" not in sent and "[email]" in sent and "[phone]" in sent


def test_server_error_falls_back_to_structured_answer(ollama):
    s = ollama(statuses=[500])
    r = ask("carbon of a 600 km rail lot")
    assert r["mode"] == "fallback" and r["citations"][0]["tool"] == "carbon_lot" and r["answer"] and r["data"]["co2e_kg"] > 0
    assert len(s.requests) == 1


def test_writing_step_failure_keeps_the_tool_grounded_text(ollama):
    s = ollama([ROUTE_CARBON], statuses=[200, 500])
    r = ask("what is the carbon of a 800 km rail lot, give me the numbers")
    assert r["mode"] == "llm" and r["citations"][0]["tool"] == "carbon_lot" and r["answer"].strip()  # structured render() text, not an error
    assert str(round(r["data"]["co2e_kg"])) in r["answer"].replace(",", "") or "CO2" in r["answer"] or "carbon" in r["answer"].lower()
    assert len(s.requests) == 2


def test_slow_model_times_out_and_falls_back(ollama):
    s = ollama([ROUTE_CARBON], delay=2.5, timeout_s=1)
    t0 = time.time(); r = ask("carbon of a 700 km rail lot")
    assert r["mode"] == "fallback" and r["citations"][0]["tool"] == "carbon_lot" and time.time() - t0 < 6
    assert len(s.requests) == 1


def test_unreachable_ollama_uses_fallback(pack1, monkeypatch):
    from config import get_settings
    monkeypatch.setenv("OLLAMA_URL", "http://127.0.0.1:9"); get_settings.cache_clear()
    from services import copilot
    assert copilot.llm_available() is False
    r = ask("carbon of a 200 km road lot")
    assert r["mode"] == "fallback" and r["citations"][0]["tool"] == "carbon_lot"
    monkeypatch.undo(); get_settings.cache_clear()


def test_non_dict_args_from_llm_do_not_crash(ollama):
    s = ollama([json.dumps({"tool": "open_alerts", "args": ["unexpected"]}), "Open alerts summary."])
    r = ask("show open alerts")
    assert r["citations"][0]["tool"] == "open_alerts" and r["answer"] and len(s.requests) == 2
    s2 = ollama([json.dumps(["not", "a", "dict"])])
    r2 = ask("carbon of a 300 km road lot")
    assert r2["mode"] == "fallback" and r2["citations"][0]["tool"] == "carbon_lot" and len(s2.requests) == 1
