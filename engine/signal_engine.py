"""Signal engine — combines derivatives metrics + historical similarity."""

from __future__ import annotations

import asyncio
import logging

from config import Settings
from data.market_data import MarketDataService
from engine.pattern_analyzer import (
    analyze_similar_episodes,
    build_episodes,
    is_price_compressed,
)
from models.types import DerivativesSnapshot, SetupType, SignalCard, SymbolInfo

logger = logging.getLogger(__name__)


def _funding_label(rate: float | None) -> str:
    if rate is None:
        return "unknown"
    if rate > 0.0003:
        return "positive"
    if rate < -0.0003:
        return "negative"
    return "neutral"


def classify_setup(
    snapshot: DerivativesSnapshot, stats: OutcomeStats
) -> SetupType:
    if stats.squeeze_probability >= 0.45 and snapshot.oi_change_pct > 35:
        return SetupType.SHORT_SQUEEZE
    if stats.pump_probability >= stats.dump_probability + 0.15:
        if snapshot.price_compression and snapshot.oi_change_pct > 40:
            return SetupType.PUMP
        return SetupType.PUMP
    if stats.dump_probability >= stats.pump_probability + 0.15:
        if snapshot.liquidation_bias == "long":
            return SetupType.LONG_LIQUIDATION
        return SetupType.DUMP
    if stats.pump_probability > 0.4 and stats.dump_probability > 0.4:
        return SetupType.FAKE_BREAKOUT
    return SetupType.NEUTRAL


class SignalEngine:
    def __init__(self, market: MarketDataService, settings: Settings) -> None:
        self._market = market
        self._settings = settings

    async def analyze_symbol(self, symbol: SymbolInfo) -> SignalCard | None:
        try:
            oi_series, price_series, metrics = await asyncio.gather(
                self._market.fetch_oi_series(symbol),
                self._market.fetch_price_series(symbol),
                self._market.fetch_snapshot_metrics(symbol),
            )
        except Exception:
            logger.exception("Failed fetching data for %s", symbol.display)
            return None

        oi_chg = metrics.get("oi_change_pct")
        if oi_chg is None or oi_chg < self._settings.oi_spike_min_pct:
            return None

        episodes = build_episodes(oi_series, price_series, self._settings)
        if len(episodes) < self._settings.min_historical_samples:
            return None

        stats = analyze_similar_episodes(episodes, float(oi_chg), self._settings)
        if stats.sample_count < self._settings.min_historical_samples:
            return None

        compressed = is_price_compressed(price_series)
        snapshot = DerivativesSnapshot(
            symbol=symbol,
            oi_change_pct=float(oi_chg),
            funding_rate=metrics.get("funding_rate"),  # type: ignore[arg-type]
            price_change_24h_pct=metrics.get("price_change_24h_pct"),  # type: ignore[arg-type]
            price_compression=compressed,
            long_short_ratio=metrics.get("long_short_ratio"),  # type: ignore[arg-type]
            liquidation_bias=metrics.get("liquidation_bias"),  # type: ignore[arg-type]
            current_price=metrics.get("price"),  # type: ignore[arg-type]
            timestamp_ms=int(metrics.get("timestamp_ms", 0)),  # type: ignore[arg-type]
        )
        setup = classify_setup(snapshot, stats)
        confidence = stats.confidence
        if confidence < self._settings.min_confidence_alert:
            return None

        if setup == SetupType.NEUTRAL:
            return None

        card = SignalCard(
            snapshot=snapshot,
            stats=stats,
            setup_type=setup,
            confidence=confidence,
        )
        return card

    async def scan_all(self, *, limit: int | None = None) -> list[SignalCard]:
        universe = self._market.universe
        if not universe:
            universe = await self._market.refresh_universe()
        if limit:
            universe = universe[:limit]

        sem = asyncio.Semaphore(self._settings.scan_concurrency)

        async def _one(sym: SymbolInfo) -> SignalCard | None:
            async with sem:
                return await self.analyze_symbol(sym)

        results = await asyncio.gather(*[_one(s) for s in universe], return_exceptions=True)
        cards: list[SignalCard] = []
        for r in results:
            if isinstance(r, SignalCard):
                cards.append(r)
        cards.sort(key=lambda c: c.confidence, reverse=True)
        logger.info("Scan complete: %d high-confidence signals", len(cards))
        return cards
