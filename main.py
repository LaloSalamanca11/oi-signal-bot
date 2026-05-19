"""
OI Derivatives Signal Bot — entry point.

Run from this directory:
    pip install -r requirements.txt
    copy .env.example .env
    python main.py
"""

from __future__ import annotations

import asyncio
import logging
import signal
import sys
from pathlib import Path

# Ensure package root is on sys.path when run as script.
_ROOT = Path(__file__).resolve().parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from bot.telegram_bot import TelegramApp
from config import load_settings
from data.market_data import MarketDataService
from engine.live_monitor import LiveMonitor
from engine.signal_engine import SignalEngine
from utils.http import create_http_client
from utils.logging_setup import setup_logging

logger = logging.getLogger("oi_signal_bot")


class Application:
    def __init__(self) -> None:
        self._settings = load_settings()
        self._shutdown = asyncio.Event()
        self._tasks: list[asyncio.Task[None]] = []

    def _stop(self) -> None:
        if not self._shutdown.is_set():
            logger.info("Shutdown requested")
            self._shutdown.set()

    def _signals(self) -> None:
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, self._stop)
            except NotImplementedError:
                signal.signal(sig, lambda *_: self._stop())

    async def run(self) -> None:
        setup_logging(self._settings)
        self._signals()

        async with create_http_client(self._settings) as http:
            market = MarketDataService(http, self._settings)
            engine = SignalEngine(market, self._settings)
            live = LiveMonitor(engine, self._settings, self._shutdown)
            telegram = TelegramApp(
                self._settings, http, market, engine, live, self._shutdown
            )
            await telegram.setup()

            self._tasks = [
                asyncio.create_task(telegram.run_polling(), name="telegram"),
                asyncio.create_task(live.run(), name="live-monitor"),
            ]
            logger.info("OI Signal Bot running (no local DB)")
            await self._shutdown.wait()
            for t in self._tasks:
                t.cancel()
            await asyncio.gather(*self._tasks, return_exceptions=True)

        logger.info("Stopped")


def main() -> None:
    try:
        asyncio.run(Application().run())
    except KeyboardInterrupt:
        pass
    except RuntimeError as exc:
        print(f"Startup failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
