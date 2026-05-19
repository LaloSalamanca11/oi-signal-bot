"""CoinGecko — symbol ranking filter only."""

from __future__ import annotations

import asyncio
import logging
import re

from config import Settings
from utils.http import HttpClient
from utils.symbols import internal_from_binance, valid_binance_ticker

logger = logging.getLogger(__name__)

_BASE_RE = re.compile(r"^[A-Z0-9]+$")


class CoinGeckoClient:
    def __init__(self, http: HttpClient, settings: Settings) -> None:
        self._http = http
        self._settings = settings

    async def fetch_ranked_bases(self) -> list[str]:
        bases: list[str] = []
        for page in range(1, self._settings.coingecko_pages + 1):
            url = f"{self._settings.coingecko_base}/coins/markets"
            params = {
                "vs_currency": "usd",
                "order": "market_cap_desc",
                "per_page": self._settings.coingecko_per_page,
                "page": page,
                "sparkline": "false",
            }
            try:
                data = await self._http.get_json(url, params=params)
            except Exception as exc:
                logger.error("CoinGecko page %d: %s", page, exc)
                break
            if isinstance(data, list):
                for coin in data:
                    sym = str(coin.get("symbol", "")).strip().upper()
                    if sym and _BASE_RE.match(sym):
                        bases.append(sym)
            await asyncio.sleep(self._settings.coingecko_delay_sec)
        return bases

    async def build_universe(self, binance_tickers: set[str], max_symbols: int) -> list[str]:
        ranked = await self.fetch_ranked_bases()
        selected: list[str] = []
        seen: set[str] = set()
        stable = {"USDT", "USDC", "BUSD", "DAI", "TUSD", "FDUSD"}

        for base in ranked:
            ticker = f"{base}USDT"
            if not valid_binance_ticker(ticker) or ticker not in binance_tickers:
                continue
            if base in stable:
                continue
            internal = internal_from_binance(ticker)
            if not internal or internal in seen:
                continue
            selected.append(internal)
            seen.add(internal)

        for ticker in sorted(binance_tickers):
            if len(selected) >= max_symbols:
                break
            if not valid_binance_ticker(ticker):
                continue
            base = ticker[:-4]
            if base in stable:
                continue
            internal = internal_from_binance(ticker)
            if internal and internal not in seen:
                selected.append(internal)
                seen.add(internal)

        return selected[:max_symbols]
