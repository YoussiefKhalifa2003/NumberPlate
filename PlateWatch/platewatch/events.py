"""Live updates. Agents publish from their threads; every open browser tab gets them through /api/stream."""

from __future__ import annotations

import asyncio
import threading
from collections import deque

from .plates import iso, now_utc


class EventBus:
    def __init__(self, keep: int = 300):
        self._subs: set[tuple[asyncio.AbstractEventLoop, asyncio.Queue]] = set()
        self._lock = threading.Lock()
        self.recent: deque = deque(maxlen=keep)
        self.seq = 0

    def publish(self, kind: str, data) -> dict:
        with self._lock:
            self.seq += 1
            event = {"id": self.seq, "kind": kind, "ts": iso(now_utc()), "data": data}
            self.recent.append(event)
            subs = list(self._subs)
        for loop, queue in subs:
            try:
                loop.call_soon_threadsafe(_offer, queue, event)
            except RuntimeError:
                self.unsubscribe((loop, queue))
        return event

    def subscribe(self) -> tuple[asyncio.AbstractEventLoop, asyncio.Queue]:
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue(maxsize=500)
        sub = (loop, queue)
        with self._lock:
            self._subs.add(sub)
        return sub

    def unsubscribe(self, sub) -> None:
        with self._lock:
            self._subs.discard(sub)

    def since(self, last_id: int) -> list[dict]:
        with self._lock:
            return [e for e in self.recent if e["id"] > last_id]


def _offer(queue: asyncio.Queue, event: dict) -> None:
    if queue.full():
        try:
            queue.get_nowait()
        except asyncio.QueueEmpty:
            pass
    queue.put_nowait(event)
