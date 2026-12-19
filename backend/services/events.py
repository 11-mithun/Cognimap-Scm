"""In-process SSE broker with role filtering. Publishable from any thread."""
from __future__ import annotations
import asyncio, json, threading, time
from dataclasses import dataclass, field

# events visible to every authenticated role unless listed here
ROLE_MIN = {"job.progress": "analyst", "admin.audit": "auditor"}
RANK = {"viewer": 1, "auditor": 1, "analyst": 2, "planner": 3, "admin": 4}


@dataclass(eq=False)
class Client:
    role: str
    q: asyncio.Queue
    loop: asyncio.AbstractEventLoop


class Broker:
    def __init__(self):
        self.clients: set[Client] = set()
        self.lock = threading.Lock()
        self.last_id = 0

    def subscribe(self, role: str) -> Client:
        c = Client(role, asyncio.Queue(maxsize=500), asyncio.get_running_loop())
        with self.lock:
            self.clients.add(c)
        return c

    def unsubscribe(self, c: Client):
        with self.lock:
            self.clients.discard(c)

    def allowed(self, etype: str, role: str) -> bool:
        need = ROLE_MIN.get(etype)
        if need is None:
            return True
        if need == "auditor":
            return role in ("auditor", "admin")
        return RANK.get(role, 0) >= RANK[need]

    def publish(self, etype: str, data: dict | None = None):
        with self.lock:
            self.last_id += 1
            msg = {"id": self.last_id, "type": etype, "data": data or {}, "ts": time.time()}
            targets = [c for c in self.clients if self.allowed(etype, c.role)]
        for c in targets:
            def put(c=c):
                try:
                    c.q.put_nowait(msg)
                except asyncio.QueueFull:
                    pass
            try:
                c.loop.call_soon_threadsafe(put)
            except RuntimeError:
                pass
        return msg


broker = Broker()


def sse_format(msg: dict) -> str:
    return f"id: {msg['id']}\nevent: {msg['type']}\ndata: {json.dumps(msg['data'])}\n\n"
