"""HTML Telegram message formatters."""

from __future__ import annotations

import html

from models.types import SetupType, SignalCard


def _esc(text: str) -> str:
    return html.escape(text, quote=False)


def _funding_text(rate: float | None) -> str:
    if rate is None:
        return "unknown"
    if rate > 0.0003:
        return "positive"
    if rate < -0.0003:
        return "negative"
    return "neutral"


def format_signal_card(card: SignalCard, *, detailed: bool = False) -> str:
    s = card.snapshot
    sym = _esc(s.symbol.display)
    oi = s.oi_change_pct
    funding = _funding_text(s.funding_rate)
    stats = card.stats
    conf_pct = card.confidence * 100
    hist_pct = stats.similarity_score

    lines = [
        f"<b>{sym}</b>",
        "",
        f"OI: <b>{oi:+.1f}%</b>",
        f"Funding: {_esc(funding)}",
    ]
    if s.liquidation_bias:
        lines.append(f"Liquidations: {_esc(s.liquidation_bias)} building")
    if s.price_compression:
        lines.append("Price: <i>compressed</i>")
    elif s.price_change_24h_pct is not None:
        lines.append(f"24h price: {s.price_change_24h_pct:+.2f}%")

    lines.extend(
        [
            "",
            "<b>Historically:</b>",
            f"Pump: {stats.pump_probability * 100:.0f}% | "
            f"Dump: {stats.dump_probability * 100:.0f}% | "
            f"Squeeze: {stats.squeeze_probability * 100:.0f}%",
            f"Avg move after signal: {stats.avg_forward_return_pct:+.1f}%",
            f"Samples: {stats.sample_count}",
            "",
            f"Historical similarity: <b>{hist_pct:.0f}%</b>",
            "",
            f"<b>Signal:</b> {_esc(card.setup_type.value)}",
            f"<b>Confidence:</b> {conf_pct:.0f}%",
        ]
    )

    if detailed:
        lines.extend(
            [
                "",
                "<i>Analysis uses in-memory historical OI + price from APIs. "
                "Not financial advice.</i>",
            ]
        )
    return "\n".join(lines)


def format_scan_header(count: int) -> str:
    return f"<b>Scan results</b> — {count} high-confidence setup(s)"


def format_help() -> str:
    return (
        "<b>OI Derivatives Signal Bot</b>\n\n"
        "Statistical analyzer for OI-driven pump/dump / squeeze setups.\n"
        "<i>No local database — data fetched from APIs on demand.</i>\n\n"
        "<b>Commands</b>\n"
        "/scan — scan top futures for high-probability setups\n"
        "/analyze SYMBOL — deep analysis (e.g. /analyze WIF)\n"
        "/top — strongest current setups\n"
        "/live — enable real-time alerts\n"
        "/stop — disable live alerts\n"
        "/help — this menu"
    )
