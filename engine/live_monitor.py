"""Live alert monitor — pushes high-confidence signals to subscribed chats."""

from __future__ import annotations

import asyncio
import logging
import time
from collections import deque
from typing import Callable, Awaitable

from config import Settings
from engine.signal_engine import SignalEngine
from models.types import SignalCard

logger = logging.getLogger(__name__)

SendFn = Callable[[int, SignalCard], Awaitable[None]]


class LiveMonitor:
    def __init__(
        self,
        engine: SignalEngine,
        settings: Settings,
        shutdown: asyncio.Event,
    ) -> None:
        self._engine = engine
        self._settings = settings
        self._shutdown = shutdown
        self._subscribers: set[int] = set()
        self._send_fn: SendFn | None = None
        self._last_alert: dict[str, float] = {}
        self._alert_times: deque[float] = deque()

    def subscribe(self, chat_id: int) -> None:
        self._subscribers.add(chat_id)
        logger.info("Live alerts enabled for chat %s", chat_id)

    def unsubscribe(self, chat_id: int) -> None:
        self._subscribers.discard(chat_id)

    def set_sender(self, fn: SendFn) -> None:
        self._send_fn = fn

    @property
    def subscriber_count(self) -> int:
        return len(self._subscribers)

    async def run(self) -> None:
        while not self._shutdown.is_set():
            if self._subscribers and self._send_fn:
                try:
                    await self._scan_and_notify()
                except Exception:
                    logger.exception("Live monitor cycle failed")
            try:
                await asyncio.wait_for(
                    self._shutdown.wait(),
                    timeout=self._settings.live_scan_interval_sec,
                )
                break
            except asyncio.TimeoutError:
                continue

    async def _scan_and_notify(self) -> None:
        cards = await self._engine.scan_all()
        now = time.time()
        while self._alert_times and now - self._alert_times[0] > 3600:
            self._alert_times.popleft()
        for card in cards[:10]:
            if len(self._alert_times) >= self._settings.max_alerts_per_hour:
                break
            sym = card.snapshot.symbol.internal
            last = self._last_alert.get(sym, 0)
            if now - last < self._settings.alert_cooldown_sec:
                continue
            for chat_id in list(self._subscribers):
                if self._send_fn:
                    await self._send_fn(chat_id, card)
            self._last_alert[sym] = now
            self._alert_times.append(now)
