"""Transient Ollama output. Only signed final submissions belong in mission history."""
from __future__ import annotations

import asyncio
import json
import threading
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from typing import Callable


class AgentStreams:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._active: dict[str, dict[str, dict]] = {}
        self._listeners: dict[str, set[Callable]] = {}

    @contextmanager
    def worker(self, mission: str, assignment: str, handle: str) -> Iterator[Callable[[str], None]]:
        def publish(text: str, done: bool = False) -> None:
            frame = {"assignment": assignment, "handle": handle, "text": text, "done": done}
            with self._lock:
                active = self._active.setdefault(mission, {})
                if done:
                    active.pop(assignment, None)
                    if not active:
                        del self._active[mission]
                else:
                    active[assignment] = frame
                for send in self._listeners.get(mission, ()):
                    send(frame)

        publish("")
        try:
            yield publish
        finally:
            publish("", True)

    async def subscribe(self, mission: str) -> AsyncIterator[str]:
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[dict] = asyncio.Queue(maxsize=128)

        def enqueue(frame: dict) -> None:
            # Snapshots allow slow clients to catch up without delaying inference.
            if queue.full():
                queue.get_nowait()
            queue.put_nowait(frame)

        def send(frame: dict) -> None:
            loop.call_soon_threadsafe(enqueue, frame)

        with self._lock:
            self._listeners.setdefault(mission, set()).add(send)
            for frame in self._active.get(mission, {}).values():
                enqueue(frame)
        try:
            yield ": connected\n\n"
            while True:
                try:
                    frame = await asyncio.wait_for(queue.get(), timeout=10)
                    yield f"data: {json.dumps(frame)}\n\n"
                except TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            with self._lock:
                listeners = self._listeners[mission]
                listeners.discard(send)
                if not listeners:
                    del self._listeners[mission]
