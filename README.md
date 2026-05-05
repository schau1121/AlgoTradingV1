# AlgoTradingV1

Personal algorithmic trading system. Built iteratively as a learning project — the goal is to understand fintech from the ground up, not glue libraries together.

**Phase 1 (current):** package scaffolding, a daily-runnable paper-trading script, and a SQLite-backed metrics store that captures equity, P&L, positions, and trade history for every run. A dashboard will live on top of this data later.

## Stack

- **Python 3.11+** managed by [uv](https://docs.astral.sh/uv/)
- **[alpaca-py](https://alpaca.markets/sdks/python/)** for paper trading + market data (US equities)
- **SQLite** for the metrics/trade log (zero-setup, queryable from anywhere)
- **structlog** for structured logging (console by default, JSON via env var)
- **typer** for the CLI

## Installation

```bash
# 1. Install uv if you don't have it
curl -LsSf https://astral.sh/uv/install.sh | sh

# 2. Clone and sync dependencies
git clone <repo-url> AlgoTradingV1
cd AlgoTradingV1
uv sync
```

## Configuration

You'll need an Alpaca paper-trading account (free, no funding required):

1. Sign up at [alpaca.markets](https://alpaca.markets)
2. Switch to **Paper Trading** in the dashboard
3. Generate an API key + secret under **API Keys**
4. Copy them into a local `.env`:

```bash
cp .env.example .env
# then edit .env and paste in your keys
```

Settings are loaded from `.env` via `ALGO_`-prefixed environment variables. See [`.env.example`](.env.example) for all available options.

## Usage

```bash
# One-time: create the SQLite database
uv run algotrading init-db

# Dry-run the daily flow — shows what would be traded without submitting
uv run algotrading run --dry-run

# Run for real (against paper)
uv run algotrading run

# Inspect state
uv run algotrading status        # latest daily snapshot
uv run algotrading history -n 30 # recent snapshots as JSON
uv run algotrading trades -n 50  # recent trades
uv run algotrading runs          # audit log of every CLI invocation
uv run algotrading strategies    # list registered strategies
```

### Daily cron

Alpaca's US equities market opens at 9:30 ET. Example cron entry (adjust for your timezone):

```cron
30 13 * * 1-5 cd /path/to/AlgoTradingV1 && /Users/$USER/.local/bin/uv run algotrading run >> ~/algotrading.log 2>&1
```

## Project layout

```
src/algotrading/
  config.py          ALGO_*-prefixed env settings
  logging.py         structlog setup
  cli.py             typer CLI entry point
  runner.py          daily flow orchestration
  broker/
    types.py         broker-agnostic Order / Position / AccountSnapshot
    alpaca.py        AlpacaBroker — thin wrapper over alpaca-py
  data/market.py     market data fetcher
  strategies/
    base.py          Strategy ABC (returns OrderIntents, doesn't submit)
    buy_hold.py      placeholder strategy
  metrics/
    db.py            SQLite schema + connection
    snapshot.py      writers: daily snapshots, trades, run lifecycle
    queries.py       readers: feeds the eventual dashboard
tests/               pytest suite
db/                  sqlite db lives here (gitignored)
```

## Metrics schema

Four tables, designed to be the data source for the future dashboard:

- **`daily_snapshots`** — one row per date: equity, cash, buying power, day P&L, cumulative P&L (both absolute + pct).
- **`position_snapshots`** — per-symbol holdings tied to each daily snapshot.
- **`trades`** — every submitted order, idempotent on `broker_order_id`.
- **`runs`** — audit log of every CLI invocation: started/ended timestamps, status, error messages.

Re-running on the same date is safe — daily snapshots upsert by date, trades dedupe by broker order ID.

## Tests

```bash
uv run pytest
```

## Disclaimer

This is a personal learning project. Paper-trading only by default. Do not run against a live account without thoroughly reviewing the code, adding risk controls, and understanding what every strategy does.
