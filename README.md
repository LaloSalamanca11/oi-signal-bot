# OI Derivatives Signal Bot

Production-grade Telegram bot that detects **high-probability pump, dump, short-squeeze, and liquidation setups** using **historical Open Interest behavior** and derivatives positioning.

## Design principles

- **No local database** — no SQLite/PostgreSQL; historical OI and price are fetched from APIs on demand
- **In-memory analysis only** — pattern statistics computed per request/scan
- **Small TTL RAM cache** — reduces duplicate API calls (default 5 minutes)
- **High-confidence alerts only** — configurable threshold (default 72%)

## Data sources

| Source | Usage |
|--------|--------|
| Binance Futures | OI history, klines, funding, long/short ratio, 24h ticker |
| CoinGecko | Top market-cap symbol ranking |
| CoinGlass (optional) | Liquidations + backup OI (`COINGLASS_API_KEY`) |

## Commands

| Command | Description |
|---------|-------------|
| `/scan` | Scan top ~400 futures for high-confidence setups |
| `/analyze WIF` | Deep analysis for one symbol |
| `/top` | Show strongest setups (from last scan) |
| `/live` | Enable real-time Telegram alerts |
| `/stop` | Disable live alerts |
| `/help` | Help + inline menu |

## Setup

```bash
cd oi_signal_bot
python -m venv .venv
.venv\Scripts\activate   # Windows
pip install -r requirements.txt
copy .env.example .env
# Edit .env — set TELEGRAM_TOKEN (required), COINGLASS_API_KEY (optional)
python main.py
```

## Configuration

See `.env.example`. Key variables:

- `TELEGRAM_TOKEN` — **required**
- `COINGLASS_API_KEY` — optional; improves liquidation bias data
- `MIN_CONFIDENCE_ALERT` — 0.0–1.0 (default `0.72`)
- `MAX_SYMBOLS` — universe size (default `400`)
- `OI_SPIKE_MIN_PCT` — minimum OI increase to consider (default `25`)

## Architecture

```
oi_signal_bot/
├── main.py
├── config.py
├── bot/           # Telegram UI, formatters, keyboards
├── data/          # Binance, CoinGlass, CoinGecko clients
├── engine/        # Pattern analyzer, signal engine, live monitor
├── models/        # Types
└── utils/         # HTTP, TTL cache, symbols, logging
```

## How signals work

1. Fetch historical OI + price (last ~30 days) from APIs into memory
2. Detect past OI spikes and measure forward price returns (default 6h)
3. Compare **current OI change** to similar historical episodes
4. Combine funding, liquidations, compression, long/short ratio
5. Emit alert only if confidence and sample count exceed thresholds

## Disclaimer

This bot provides statistical derivatives analytics, **not financial advice**. Past OI behavior does not guarantee future results. API availability and rate limits apply.
