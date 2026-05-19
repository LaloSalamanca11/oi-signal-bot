"""Application configuration — environment variables only, no secrets in code."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")


def _env(key: str, default: str = "") -> str:
    return os.environ.get(key, default).strip()


def _env_int(key: str, default: int) -> int:
    raw = os.environ.get(key)
    return default if raw is None else int(raw)


def _env_float(key: str, default: float) -> float:
    raw = os.environ.get(key)
    return default if raw is None else float(raw)


def _env_bool(key: str, default: bool) -> bool:
    raw = os.environ.get(key)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def require_telegram_token() -> str:
    token = _env("TELEGRAM_TOKEN") or _env("OI_SIGNAL_BOT_TOKEN")
    if not token:
        raise RuntimeError("Missing TELEGRAM_TOKEN (or OI_SIGNAL_BOT_TOKEN)")
    return token


@dataclass(frozen=True)
class Settings:
    telegram_token: str
    coinglass_api_key: str
    log_level: str
    log_json: bool

    max_symbols: int
    scan_concurrency: int
    http_timeout_sec: float
    max_retries: int
    retry_base_delay_sec: float
    retry_max_delay_sec: float

    cache_ttl_sec: int
    cache_max_entries: int

    live_scan_interval_sec: int
    min_confidence_alert: float
    min_historical_samples: int
    oi_spike_min_pct: float
    oi_similarity_band_pct: float
    outcome_horizon_hours: int
    pump_threshold_pct: float
    dump_threshold_pct: float

    alert_cooldown_sec: int
    max_alerts_per_hour: int

    binance_fapi_base: str
    coinglass_base: str
    coingecko_base: str

    coingecko_per_page: int
    coingecko_pages: int
    coingecko_delay_sec: float

    hist_lookback_days: int
    command_cooldown_sec: float


def load_settings() -> Settings:
    return Settings(
        telegram_token=require_telegram_token(),
        coinglass_api_key=_env("COINGLASS_API_KEY"),
        log_level=_env("LOG_LEVEL", "INFO").upper(),
        log_json=_env_bool("LOG_JSON", False),
        max_symbols=_env_int("MAX_SYMBOLS", 400),
        scan_concurrency=_env_int("SCAN_CONCURRENCY", 12),
        http_timeout_sec=_env_float("HTTP_TIMEOUT_SEC", 30.0),
        max_retries=_env_int("MAX_RETRIES", 5),
        retry_base_delay_sec=_env_float("RETRY_BASE_DELAY_SEC", 1.0),
        retry_max_delay_sec=_env_float("RETRY_MAX_DELAY_SEC", 60.0),
        cache_ttl_sec=_env_int("CACHE_TTL_SEC", 300),
        cache_max_entries=_env_int("CACHE_MAX_ENTRIES", 2000),
        live_scan_interval_sec=_env_int("LIVE_SCAN_INTERVAL_SEC", 300),
        min_confidence_alert=_env_float("MIN_CONFIDENCE_ALERT", 0.72),
        min_historical_samples=_env_int("MIN_HISTORICAL_SAMPLES", 8),
        oi_spike_min_pct=_env_float("OI_SPIKE_MIN_PCT", 25.0),
        oi_similarity_band_pct=_env_float("OI_SIMILARITY_BAND_PCT", 8.0),
        outcome_horizon_hours=_env_int("OUTCOME_HORIZON_HOURS", 6),
        pump_threshold_pct=_env_float("PUMP_THRESHOLD_PCT", 3.0),
        dump_threshold_pct=_env_float("DUMP_THRESHOLD_PCT", -3.0),
        alert_cooldown_sec=_env_int("ALERT_COOLDOWN_SEC", 900),
        max_alerts_per_hour=_env_int("MAX_ALERTS_PER_HOUR", 20),
        binance_fapi_base="https://fapi.binance.com",
        coinglass_base="https://open-api-v4.coinglass.com",
        coingecko_base="https://api.coingecko.com/api/v3",
        coingecko_per_page=250,
        coingecko_pages=2,
        coingecko_delay_sec=1.2,
        hist_lookback_days=_env_int("HIST_LOOKBACK_DAYS", 30),
        command_cooldown_sec=_env_float("COMMAND_COOLDOWN_SEC", 2.0),
    )
