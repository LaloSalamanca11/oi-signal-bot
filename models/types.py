"""Domain types for the OI signal engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class SetupType(str, Enum):
    PUMP = "HIGH PROBABILITY PUMP"
    DUMP = "HIGH PROBABILITY DUMP"
    SHORT_SQUEEZE = "SHORT SQUEEZE"
    LONG_LIQUIDATION = "LONG LIQUIDATION RISK"
    FAKE_BREAKOUT = "FAKE BREAKOUT / TRAP"
    NEUTRAL = "NEUTRAL / UNCLEAR"


@dataclass(frozen=True, slots=True)
class SymbolInfo:
    """Canonical symbol: BASE-PERP-USDT."""

    internal: str
    base: str
    binance: str
    display: str


@dataclass(frozen=True, slots=True)
class DerivativesSnapshot:
    symbol: SymbolInfo
    oi_change_pct: float
    funding_rate: float | None
    price_change_24h_pct: float | None
    price_compression: bool
    long_short_ratio: float | None
    liquidation_bias: str | None  # "long", "short", "neutral"
    current_price: float | None
    timestamp_ms: int


@dataclass(frozen=True, slots=True)
class HistoricalEpisode:
    """One historical OI spike and what price did afterward."""

    spike_time_ms: int
    oi_change_pct: float
    forward_return_pct: float
    horizon_hours: int


@dataclass
class OutcomeStats:
    sample_count: int
    pump_probability: float
    dump_probability: float
    squeeze_probability: float
    avg_forward_return_pct: float
    median_forward_return_pct: float
    similarity_score: float

    @property
    def confidence(self) -> float:
        """Overall confidence from sample size + directional clarity."""
        if self.sample_count < 1:
            return 0.0
        dominant = max(self.pump_probability, self.dump_probability, self.squeeze_probability)
        sample_factor = min(1.0, self.sample_count / 25.0)
        clarity = abs(self.pump_probability - self.dump_probability)
        return min(0.99, dominant * 0.55 + sample_factor * 0.25 + clarity * 0.2)


@dataclass
class SignalCard:
    snapshot: DerivativesSnapshot
    stats: OutcomeStats
    setup_type: SetupType
    confidence: float
    headline: str = ""
    notes: list[str] = field(default_factory=list)
