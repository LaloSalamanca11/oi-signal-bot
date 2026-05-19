"""
Historical OI pattern analysis — entirely in memory, no database.

Compares past OI spikes to forward price returns to estimate pump/dump probability.
"""

from __future__ import annotations

import logging
from bisect import bisect_left

from config import Settings
from models.types import HistoricalEpisode, OutcomeStats

logger = logging.getLogger(__name__)


def _price_at_or_after(
    prices: list[tuple[int, float]], target_ms: int
) -> float | None:
    if not prices:
        return None
    times = [p[0] for p in prices]
    idx = bisect_left(times, target_ms)
    if idx >= len(prices):
        return prices[-1][1]
    return prices[idx][1]


def detect_oi_spikes(
    oi_series: list[tuple[int, float]],
    *,
    window: int = 4,
    min_spike_pct: float,
) -> list[tuple[int, float]]:
    """Return list of (timestamp_ms, oi_change_pct) for each detected spike."""
    if len(oi_series) <= window:
        return []
    spikes: list[tuple[int, float]] = []
    for i in range(window, len(oi_series)):
        ts, oi_now = oi_series[i]
        _, oi_old = oi_series[i - window]
        if oi_old <= 0:
            continue
        pct = ((oi_now - oi_old) / oi_old) * 100.0
        if pct >= min_spike_pct:
            spikes.append((ts, pct))
    return spikes


def build_episodes(
    oi_series: list[tuple[int, float]],
    price_series: list[tuple[int, float]],
    settings: Settings,
) -> list[HistoricalEpisode]:
    spikes = detect_oi_spikes(
        oi_series, window=4, min_spike_pct=settings.oi_spike_min_pct * 0.6
    )
    horizon_ms = settings.outcome_horizon_hours * 3600 * 1000
    episodes: list[HistoricalEpisode] = []
    for ts, oi_pct in spikes:
        p0 = _price_at_or_after(price_series, ts)
        p1 = _price_at_or_after(price_series, ts + horizon_ms)
        if p0 is None or p1 is None or p0 <= 0:
            continue
        fwd = ((p1 - p0) / p0) * 100.0
        episodes.append(
            HistoricalEpisode(
                spike_time_ms=ts,
                oi_change_pct=oi_pct,
                forward_return_pct=fwd,
                horizon_hours=settings.outcome_horizon_hours,
            )
        )
    return episodes


def analyze_similar_episodes(
    episodes: list[HistoricalEpisode],
    current_oi_change_pct: float,
    settings: Settings,
) -> OutcomeStats:
    band = settings.oi_similarity_band_pct
    similar = [
        e
        for e in episodes
        if abs(e.oi_change_pct - current_oi_change_pct) <= band
    ]
    if not similar:
        similar = sorted(
            episodes, key=lambda e: abs(e.oi_change_pct - current_oi_change_pct)
        )[: max(settings.min_historical_samples, 12)]

    n = len(similar)
    if n == 0:
        return OutcomeStats(0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)

    pump = dump = squeeze = 0
    returns: list[float] = []
    for e in similar:
        returns.append(e.forward_return_pct)
        if e.forward_return_pct >= settings.pump_threshold_pct:
            pump += 1
        elif e.forward_return_pct <= settings.dump_threshold_pct:
            dump += 1
        if e.forward_return_pct >= settings.pump_threshold_pct * 2:
            squeeze += 1

    avg_ret = sum(returns) / n
    sorted_ret = sorted(returns)
    median = sorted_ret[n // 2]
    similarity = 1.0 - min(1.0, abs(sum(e.oi_change_pct for e in similar) / n - current_oi_change_pct) / 50.0)

    return OutcomeStats(
        sample_count=n,
        pump_probability=pump / n,
        dump_probability=dump / n,
        squeeze_probability=squeeze / n,
        avg_forward_return_pct=avg_ret,
        median_forward_return_pct=median,
        similarity_score=similarity * 100.0,
    )


def is_price_compressed(price_series: list[tuple[int, float]], *, bars: int = 24) -> bool:
    """True if recent range is tight vs longer lookback (compression)."""
    if len(price_series) < bars + 10:
        return False
    recent = [p[1] for p in price_series[-bars:]]
    longer = [p[1] for p in price_series[-(bars * 3) :]]
    r_high, r_low = max(recent), min(recent)
    l_high, l_low = max(longer), min(longer)
    if l_high <= l_low or r_low <= 0:
        return False
    recent_range_pct = (r_high - r_low) / r_low * 100
    longer_range_pct = (l_high - l_low) / l_low * 100
    return recent_range_pct < longer_range_pct * 0.45
