"""AG-UI-compatible event stream over Server-Sent Events.

Event names and camelCase fields follow the AG-UI protocol
(RUN_STARTED, STEP_STARTED, TEXT_MESSAGE_CONTENT, STATE_SNAPSHOT, CUSTOM, RUN_FINISHED, RUN_ERROR)
so an AG-UI client can consume the stream; DISCUTOX's own frontend reads the same events.
No AG-UI SDK dependency is needed for this subset.
"""
from __future__ import annotations

import asyncio
import json
import time
from typing import Any


class EventStream:
    def __init__(self, thread_id: str, run_id: str):
        self.thread_id, self.run_id = thread_id, run_id
        self.queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()
        self.message_id = f"msg_{run_id}"
        self.activity: list[dict[str, Any]] = []
        self._t0 = time.time()

    async def emit(self, type_: str, **fields: Any) -> None:
        await self.queue.put({"type": type_, "timestamp": int(time.time() * 1000), **fields})

    async def run_started(self) -> None:
        await self.emit("RUN_STARTED", threadId=self.thread_id, runId=self.run_id)

    async def step(self, name: str, started: bool = True) -> None:
        await self.emit("STEP_STARTED" if started else "STEP_FINISHED", stepName=name)

    async def activity_event(self, kind: str, message: str, **data: Any) -> None:
        """Research activity (real operations only). Kept for the Research tab."""
        entry = {"kind": kind, "message": message, "t": round(time.time() - self._t0, 2), **data}
        self.activity.append(entry)
        await self.emit("CUSTOM", name="activity", value=entry)

    async def custom(self, name: str, value: Any) -> None:
        await self.emit("CUSTOM", name=name, value=value)

    async def state(self, snapshot: dict[str, Any]) -> None:
        await self.emit("STATE_SNAPSHOT", snapshot=snapshot)

    async def text_start(self) -> None:
        await self.emit("TEXT_MESSAGE_START", messageId=self.message_id, role="assistant")

    async def text_delta(self, delta: str) -> None:
        await self.emit("TEXT_MESSAGE_CONTENT", messageId=self.message_id, delta=delta)

    async def text_end(self) -> None:
        await self.emit("TEXT_MESSAGE_END", messageId=self.message_id)

    async def finished(self, result: dict[str, Any]) -> None:
        await self.emit("RUN_FINISHED", threadId=self.thread_id, runId=self.run_id, result=result)

    async def error(self, message: str, code: str) -> None:
        await self.emit("RUN_ERROR", message=message, code=code)

    async def close(self) -> None:
        await self.queue.put(None)

    @staticmethod
    def encode(event: dict[str, Any]) -> str:
        return f"data: {json.dumps(event, ensure_ascii=False, default=str)}\n\n"
