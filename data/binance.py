"""Binance USDT-M futures market data (no local storage)."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

import aiohttp

from config import Settings
from utils.http import HttpClient

logger = logging.getLogger(__name__)


def _ts_ms(raw: int) -> int:
    if raw < 1_000_000_000_000:
        return raw * 1000
    return raw


class BinanceClient:
    def __init__(self, http: HttpClient, settings: Settings, sem: asyncio.Semaphore) -> None:
        self._http = http
        self._settings = settings
        self._sem = sem
        self._base = settings.binance_fapi_base

    async def fetch_perpetual_symbols(self) -> set[str]:
        url = f"{self._base}/fapi/v1/exchangeInfo"
        data = await self._http.get_json(url)
        out: set[str] = set()
        if not isinstance(data, dict):
            return out
        for item in data.get("symbols", []):
            if (
                item.get("contractType") == "PERPETUAL"
                and item.get("quoteAsset") == "USDT"
                and item.get("status") == "TRADING"
            ):
                sym = str(item.get("symbol", "")).upper()
                if sym:
                    out.add(sym)
        return out

    async def fetch_oi_history(
        self, ticker: str, *, period: str = "1h", limit: int = 500
    ) -> list[tuple[int, float]]:
        """Returns [(timestamp_ms, open_interest), ...] sorted ascending."""
        url = f"{self._base}/futures/data/openInterestHist"
        params = {"symbol": ticker, "period": period, "limit": min(limit, 500)}
        async with self._sem:
            try:
                data = await self._http.get_json(url, params=params)
            except aiohttp.ClientResponseError as exc:
                if exc.status in (400, 404):
                    return []
                raise
        if not isinstance(data, list):
            return []
        rows: list[tuple[int, float]] = []
        for item in data:
            ts = _ts_ms(int(item.get("timestamp", 0)))
            raw = item.get("sumOpenInterest")
            if raw is None or ts <= 0:
                continue
            oi = float(raw)
            if oi > 0:
                rows.append((ts, oi))
        rows.sort(key=lambda x: x[0])
        return rows

    async def fetch_klines(
        self, ticker: str, *, interval: str = "1h", limit: int = 500
    ) -> list[tuple[int, float]]:
        """Returns [(close_time_ms, close_price), ...] sorted ascending."""
        url = f"{self._base}/fapi/v1/klines"
        params = {"symbol": ticker, "interval": interval, "limit": min(limit, 1500)}
        async with self._sem:
            try:
                data = await self._http.get_json(url, params=params)
            except aiohttp.ClientResponseError as exc:
                if exc.status in (400, 404):
                    return []
                raise
        if not isinstance(data, list):
            return []
        rows: list[tuple[int, float]] = []
        for k in data:
            if len(k) < 5:
                continue
            close_time = _ts_ms(int(k[6]) if len(k) > 6 else int(k[0]))
            close_price = float(k[4])
            if close_price > 0:
                rows.append((close_time, close_price))
        rows.sort(key=lambda x: x[0])
        return rows

    async def fetch_funding_rate(self, ticker: str) -> float | None:
        url = f"{self._base}/fapi/v1/premiumIndex"
        async with self._sem:
            try:
                data = await self._http.get_json(url, params={"symbol": ticker})
            except aiohttp.ClientResponseError:
                return None
        if not isinstance(data, dict):
            return None
        raw = data.get("lastFundingRate")
        return float(raw) if raw is not None else None

    async def fetch_long_short_ratio(self, ticker: str) -> float | None:
        url = f"{self._base}/futures/data/globalLongShortAccountRatio"
        params = {"symbol": ticker, "period": "1h", "limit": 1}
        async with self._sem:
            try:
                data = await self._http.get_json(url, params=params)
            except aiohttp.ClientResponseError:
                return None
        if not isinstance(data, list) or not data:
            return None
        raw = data[-1].get("longShortRatio")
        return float(raw) if raw is not None else None

    async def fetch_ticker_24h(self, ticker: str) -> tuple[float | None, float | None]:
        """Returns (last_price, price_change_pct_24h)."""
        url = f"{self._base}/fapi/v1/ticker/24hr"
        async with self._sem:
            try:
                data = await self._http.get_json(url, params={"symbol": ticker})
            except aiohttp.ClientResponseError:
                return None, None
        if not isinstance(data, dict):
            return None, None
        price = float(data["lastPrice"]) if data.get("lastPrice") else None
        chg = float(data["priceChangePercent"]) if data.get("priceChangePercent") else None
        return price, chg

    async def fetch_open_interest_change_pct(
        self, ticker: str, *, lookback_hours: int = 4
    ) -> float | None:
        """OI % change over lookback using 1h history."""
        hist = await self.fetch_oi_history(ticker, period="1h", limit=max(lookback_hours + 2, 10))
        if len(hist) < 2:
            return None
        old_oi = hist[-(lookback_hours + 1)][1] if len(hist) > lookback_hours else hist[0][1]
        new_oi = hist[-1][1]
        if old_oi <= 0:
            return None
        return ((new_oi - old_oi) / old_oi) * 100.0
