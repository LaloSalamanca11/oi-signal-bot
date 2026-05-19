"""Unified market data facade — APIs only, TTL RAM cache."""

from __future__ import annotations

import asyncio
import logging
import time

from config import Settings
from data.binance import BinanceClient
from data.coingecko import CoinGeckoClient
from data.coinglass import CoinGlassClient
from models.types import SymbolInfo
from utils.cache import TTLCache
from utils.http import HttpClient
from utils.symbols import binance_from_internal, display_name, internal_from_binance

logger = logging.getLogger(__name__)


class MarketDataService:
    def __init__(self, http: HttpClient, settings: Settings) -> None:
        self._settings = settings
        self._sem = asyncio.Semaphore(settings.scan_concurrency)
        self._binance = BinanceClient(http, settings, self._sem)
        self._coinglass = CoinGlassClient(http, settings)
        self._coingecko = CoinGeckoClient(http, settings)
        self._cache: TTLCache[object] = TTLCache(settings.cache_max_entries, settings.cache_ttl_sec)
        self._universe: list[SymbolInfo] = []

    @property
    def universe(self) -> list[SymbolInfo]:
        return list(self._universe)

    async def refresh_universe(self) -> list[SymbolInfo]:
        cache_key = "universe"
        cached = self._cache.get(cache_key)
        if isinstance(cached, list) and cached:
            self._universe = cached
            return self._universe

        binance_set = await self._binance.fetch_perpetual_symbols()
        internals = await self._coingecko.build_universe(binance_set, self._settings.max_symbols)
        symbols: list[SymbolInfo] = []
        for internal in internals:
            ticker = binance_from_internal(internal)
            if not ticker:
                continue
            base = display_name(internal)
            symbols.append(SymbolInfo(internal=internal, base=base, binance=ticker, display=base))
        self._universe = symbols
        self._cache.set(cache_key, symbols)
        logger.info("Universe loaded: %d symbols", len(symbols))
        return symbols

    def symbol_info(self, query: str) -> SymbolInfo | None:
        q = query.upper().strip()
        if q.endswith("USDT") and not q.endswith("-PERP-USDT"):
            internal = internal_from_binance(q)
        elif q.endswith("-PERP-USDT"):
            internal = q
        else:
            internal = f"{q}-PERP-USDT"
        for s in self._universe:
            if s.internal == internal or s.base == q.replace("USDT", ""):
                return s
        ticker = binance_from_internal(internal or "")
        if ticker:
            return SymbolInfo(
                internal=internal or f"{q}-PERP-USDT",
                base=display_name(internal or q),
                binance=ticker,
                display=display_name(internal or q),
            )
        return None

    async def fetch_oi_series(self, symbol: SymbolInfo) -> list[tuple[int, float]]:
        key = f"oi:{symbol.binance}"
        cached = self._cache.get(key)
        if isinstance(cached, list):
            return cached
        rows = await self._binance.fetch_oi_history(
            symbol.binance, period="1h", limit=min(500, self._settings.hist_lookback_days * 24)
        )
        if len(rows) < 10 and self._coinglass.enabled:
            cg = await self._coinglass.fetch_oi_history(symbol.base)
            if len(cg) > len(rows):
                rows = cg
        self._cache.set(key, rows)
        return rows

    async def fetch_price_series(self, symbol: SymbolInfo) -> list[tuple[int, float]]:
        key = f"px:{symbol.binance}"
        cached = self._cache.get(key)
        if isinstance(cached, list):
            return cached
        rows = await self._binance.fetch_klines(
            symbol.binance, interval="1h", limit=min(500, self._settings.hist_lookback_days * 24)
        )
        self._cache.set(key, rows)
        return rows

    async def fetch_snapshot_metrics(self, symbol: SymbolInfo) -> dict[str, object]:
        ticker = symbol.binance
        funding, lsr, (price, chg24) = await asyncio.gather(
            self._binance.fetch_funding_rate(ticker),
            self._binance.fetch_long_short_ratio(ticker),
            self._binance.fetch_ticker_24h(ticker),
        )
        oi_chg = await self._binance.fetch_open_interest_change_pct(ticker, lookback_hours=4)
        liq_bias = await self._coinglass.fetch_liquidation_bias(ticker)
        return {
            "oi_change_pct": oi_chg,
            "funding_rate": funding,
            "long_short_ratio": lsr,
            "price": price,
            "price_change_24h_pct": chg24,
            "liquidation_bias": liq_bias,
            "timestamp_ms": int(time.time() * 1000),
        }
