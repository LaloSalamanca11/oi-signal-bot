"""Symbol normalization — internal BASE-PERP-USDT only."""

from __future__ import annotations

import re

_BINANCE_TICKER_RE = re.compile(r"^[A-Z0-9]+USDT$")
_INTERNAL_RE = re.compile(r"^([A-Z0-9]+)-PERP-USDT$")


def is_ascii_alnum(s: str) -> bool:
    try:
        s.encode("ascii")
        return True
    except UnicodeEncodeError:
        return False


def valid_binance_ticker(ticker: str) -> bool:
    if not ticker or not is_ascii_alnum(ticker):
        return False
    return _BINANCE_TICKER_RE.fullmatch(ticker.upper()) is not None


def internal_from_binance(ticker: str) -> str | None:
    if not valid_binance_ticker(ticker):
        return None
    base = ticker.upper()[:-4]
    return f"{base}-PERP-USDT"


def binance_from_internal(internal: str) -> str | None:
    m = _INTERNAL_RE.match(internal)
    if not m:
        return None
    ticker = f"{m.group(1)}USDT"
    return ticker if valid_binance_ticker(ticker) else None


def display_name(internal: str) -> str:
    m = _INTERNAL_RE.match(internal)
    return m.group(1) if m else internal
