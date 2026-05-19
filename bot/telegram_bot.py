"""Telegram bot — commands, inline keyboard, live alerts."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any

from config import Settings
from bot.formatters import format_help, format_scan_header, format_signal_card
from bot.keyboards import main_menu_keyboard
from engine.live_monitor import LiveMonitor
from engine.signal_engine import SignalEngine
from data.market_data import MarketDataService
from models.types import SignalCard
from utils.http import HttpClient

logger = logging.getLogger(__name__)

TELEGRAM_API = "https://api.telegram.org"


class TelegramApp:
    def __init__(
        self,
        settings: Settings,
        http: HttpClient,
        market: MarketDataService,
        engine: SignalEngine,
        live: LiveMonitor,
        shutdown: asyncio.Event,
    ) -> None:
        self._settings = settings
        self._http = http
        self._market = market
        self._engine = engine
        self._live = live
        self._shutdown = shutdown

        self._base = f"{TELEGRAM_API}/bot{settings.telegram_token}"

        self._offset: int | None = None
        self._last_cmd: dict[int, float] = {}
        self._cmd_tasks: set[asyncio.Task] = set()
        self._top_cache: list[SignalCard] = []

    async def setup(self) -> None:
        await self._api("deleteWebhook", {"drop_pending_updates": "true"})
        self._live.set_sender(self._send_signal)
        await self._market.refresh_universe()

    async def run_polling(self) -> None:
        while not self._shutdown.is_set():
            try:
                await self._poll()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Poll error")
                await asyncio.sleep(3)

    async def _poll(self) -> None:
        params: dict[str, Any] = {
            "timeout": 50,
            "allowed_updates": json.dumps(["message", "callback_query"]),
        }

        if self._offset is not None:
            params["offset"] = self._offset

        data = await self._api("getUpdates", params)

        if not isinstance(data, dict):
            return

        if not data.get("ok"):
            return

        for upd in data.get("result", []):
            self._offset = int(upd["update_id"]) + 1

            if "message" in upd:
                task = asyncio.create_task(
                    self._on_message(upd["message"])
                )
                self._cmd_tasks.add(task)
                task.add_done_callback(self._cmd_tasks.discard)

            elif "callback_query" in upd:
                task = asyncio.create_task(
                    self._on_callback(upd["callback_query"])
                )
                self._cmd_tasks.add(task)
                task.add_done_callback(self._cmd_tasks.discard)

    async def _on_message(self, message: dict[str, Any]) -> None:
        chat = message.get("chat") or {}
        chat_id = chat.get("id")
        text = message.get("text") or ""

        if chat_id is None:
            return

        chat_id = int(chat_id)

        if text.startswith("/start"):
            await self._send(chat_id, format_help(), with_menu=True)
            return

        if not text.startswith("/"):
            return

        await self._handle_command(chat_id, text.strip())

    async def _on_callback(self, cb: dict[str, Any]) -> None:
        chat_id = cb.get("message", {}).get("chat", {}).get("id")
        data = cb.get("data") or ""

        if chat_id is None:
            return

        chat_id = int(chat_id)

        if data.startswith("cmd:"):
            cmd = "/" + data.split(":", 1)[1]
            await self._handle_command(chat_id, cmd)

    def _cooldown(self, chat_id: int) -> bool:
        now = time.time()

        if now - self._last_cmd.get(chat_id, 0) < self._settings.command_cooldown_sec:
            return True

        self._last_cmd[chat_id] = now
        return False

    async def _handle_command(self, chat_id: int, text: str) -> None:
        if self._cooldown(chat_id):
            await self._send(chat_id, "Please wait before the next command.")
            return

        parts = text.split()
        cmd = parts[0].split("@")[0].lower()

        if cmd in ("/start", "/help"):
            await self._send(chat_id, format_help(), with_menu=True)

        elif cmd == "/scan":
            await self._cmd_scan(chat_id)

        elif cmd == "/analyze":
            await self._cmd_analyze(chat_id, parts[1:])

        elif cmd == "/top":
            await self._cmd_top(chat_id)

        elif cmd == "/live":
            self._live.subscribe(chat_id)

            await self._send(
                chat_id,
                "🔔 <b>Live alerts enabled</b>\nYou will receive high-confidence signals only.",
                with_menu=True,
            )

        elif cmd == "/stop":
            self._live.unsubscribe(chat_id)

            await self._send(
                chat_id,
                "🔕 Live alerts disabled.",
                with_menu=True,
            )

        else:
            await self._send(
                chat_id,
                "Unknown command. Use /help",
                with_menu=True,
            )

    async def _cmd_scan(self, chat_id: int) -> None:
        await self._send(
            chat_id,
            "⏳ Scanning top futures… this may take a few minutes.",
        )

        cards = await self._engine.scan_all()

        self._top_cache = cards

        if not cards:
            await self._send(
                chat_id,
                "No high-confidence setups found right now.",
            )
            return

        await self._send(
            chat_id,
            format_scan_header(len(cards)),
        )

        for card in cards[:8]:
            await self._send(
                chat_id,
                format_signal_card(card),
            )

            await asyncio.sleep(0.3)

    async def _cmd_analyze(self, chat_id: int, args: list[str]) -> None:
        if not args:
            await self._send(
                chat_id,
                "Usage: /analyze SYMBOL\nExample: /analyze WIF",
            )
            return

        sym = self._market.symbol_info(args[0])

        if not sym:
            await self._send(
                chat_id,
                f"Symbol not found: {args[0]}",
            )
            return

        await self._send(
            chat_id,
            f"⏳ Analyzing <b>{sym.display}</b>…",
        )

        card = await self._engine.analyze_symbol(sym)

        if not card:
            await self._send(
                chat_id,
                f"No strong setup found for <b>{sym.display}</b>",
            )
            return

        await self._send(
            chat_id,
            format_signal_card(card, detailed=True),
        )

    async def _cmd_top(self, chat_id: int) -> None:
        if not self._top_cache:
            await self._send(
                chat_id,
                "⏳ Running quick scan…",
            )

            self._top_cache = await self._engine.scan_all()

        if not self._top_cache:
            await self._send(
                chat_id,
                "No strong setups found.",
            )
            return

        for card in self._top_cache[:5]:
            await self._send(
                chat_id,
                format_signal_card(card),
            )

            await asyncio.sleep(0.25)

    async def _send_signal(
        self,
        chat_id: int,
        card: SignalCard,
    ) -> None:
        text = "🚨 <b>LIVE ALERT</b>\n\n" + format_signal_card(card)

        await self._send(chat_id, text)

    async def _send(
        self,
        chat_id: int,
        text: str,
        *,
        with_menu: bool = False,
    ) -> None:
        params: dict[str, Any] = {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": "true",
        }

        if with_menu:
            params["reply_markup"] = main_menu_keyboard()

        await self._api("sendMessage", params)

    async def _api(
        self,
        endpoint: str,
        params: dict[str, Any] | None = None,
    ) -> Any:
        url = f"{self._base}/{endpoint}"

        return await self._http.get_json(
            url,
            params=params,
        )