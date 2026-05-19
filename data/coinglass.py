"""CoinGlass API — optional enrichment (requires API key)."""

from __future__ import annotations

import logging
from typing import Any

import aiohttp

from config import Settings
from utils.http import HttpClient

logger = logging.getLogger(__name__)


class CoinGlassClient:
    """
    CoinGlass open API v4.
    Set COINGLASS_API_KEY in .env — if missing, methods return None/empty.
    """

    def __init__(self, http: HttpClient, settings: Settings) -> None:
        self._http = http
        self._settings = settings
        self._enabled = bool(settings.coinglass_api_key)

    @property
    def enabled(self) -> bool:
        return self._enabled

    def _headers(self) -> dict[str, str]:
        return {"CG-API-KEY": self._settings.coinglass_api_key}

    async def fetch_oi_history(
        self, symbol: str, *, interval: str = "1h", limit: int = 500
    ) -> list[tuple[int, float]]:
        if not self._enabled:
            return []
        # CoinGlass uses coin symbol e.g. BTC
        base = symbol.replace("USDT", "").replace("-PERP-USDT", "")
        url = f"{self._settings.coinglass_base}/api/futures/open-interest/history"
        params = {
            "symbol": base,
            "interval": interval,
            "limit": limit,
            "exchange": "Binance",
        }
        try:
            data = await self._http.get_json(url, params=params, headers=self._headers())
        except Exception as exc:
            logger.debug("CoinGlass OI history failed for %s: %s", symbol, exc)
            return []
        return self._parse_oi_series(data)

    async def fetch_liquidation_bias(self, symbol: str) -> str | None:
        """Rough bias: long / short / neutral from recent liquidation data."""
        if not self._enabled:
            return None
        base = symbol.replace("USDT", "")
        url = f"{self._settings.coinglass_base}/api/futures/liquidation/history"
        params = {"symbol": base, "interval": "1h", "limit": 24, "exchange": "Binance"}
        try:
            data = await self._http.get_json(url, params=params, headers=self._headers())
        except Exception:
            return None
        if not isinstance(data, dict):
            return None
        items = data.get("data") or data.get("list") or []
        if not isinstance(items, list) or not items:
            return None
        long_liq = short_liq = 0.0
        for row in items[-12:]:
            if not isinstance(row, dict):
                continue
            long_liq += float(row.get("longLiquidationUsd", row.get("longVolUsd", 0)) or 0)
            short_liq += float(row.get("shortLiquidationUsd", row.get("shortVolUsd", 0)) or 0)
        if long_liq > short_liq * 1.3:
            return "long"
        if short_liq > long_liq * 1.3:
            return "short"
        return "neutral"

    @staticmethod
    def _parse_oi_series(data: Any) -> list[tuple[int, float]]:
        rows: list[tuple[int, float]] = []
        items = data
        if isinstance(data, dict):
            items = data.get("data") or data.get("list") or []
        if not isinstance(items, list):
            return rows
        for item in items:
            if not isinstance(item, dict):
                continue
            ts = int(item.get("t", item.get("time", item.get("timestamp", 0))) or 0)
            if ts < 1_000_000_000_000:
                ts *= 1000
            oi = item.get("o", item.get("openInterest", item.get("sumOpenInterest")))
            if oi is None or ts <= 0:
                continue
            rows.append((ts, float(oi)))
        rows.sort(key=lambda x: x[0])
        return rows
