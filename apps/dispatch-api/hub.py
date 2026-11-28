from __future__ import annotations

import asyncio
from typing import Any

Message = dict[str, Any]


class Subscription:
    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        self.loop = loop
        self.queue: asyncio.Queue[Message] = asyncio.Queue()


class BroadcastHub:
    """Fan-out from any thread to the asyncio queues of connected websocket clients."""

    def __init__(self) -> None:
        self._subs: set[Subscription] = set()

    def subscribe(self) -> Subscription:
        sub = Subscription(asyncio.get_running_loop())
        self._subs.add(sub)
        return sub

    def unsubscribe(self, sub: Subscription) -> None:
        self._subs.discard(sub)

    def publish(self, message: Message) -> None:
        for sub in list(self._subs):
            try:
                sub.loop.call_soon_threadsafe(sub.queue.put_nowait, message)
            except RuntimeError:
                self._subs.discard(sub)
