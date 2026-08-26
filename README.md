# stock-bot

**A personal Telegram bot that monitors your stock portfolio and delivers AI-powered news alerts, every day, automatically.**

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white" />
  <img src="https://img.shields.io/badge/Telegram-Bot-2CA5E0?style=for-the-badge&logo=telegram&logoColor=white" />
  <img src="https://img.shields.io/badge/OpenAI-GPT--4o--mini-412991?style=for-the-badge&logo=openai&logoColor=white" />
  <img src="https://img.shields.io/badge/SQLite-003B57?style=for-the-badge&logo=sqlite&logoColor=white" />
  <img src="https://img.shields.io/badge/yfinance-Data-FF6F00?style=for-the-badge&logo=yahoo&logoColor=white" />
  <img src="https://img.shields.io/badge/python--telegram--bot-20.7-blue?style=for-the-badge&logo=telegram&logoColor=white" />
</p>

---

## Overview

Built this because I got tired of manually checking news for every ticker I care about. stock-bot runs 24/7, keeps tabs on a portfolio of stocks, and pings you on Telegram when something new drops. Every morning it sends an AI-summarized digest of the overnight news for every stock you're tracking. Catch up in under a minute.

---

## What's New

**Position tracking, portfolio P/L, and technicals** — this bot went from a watchlist + news feed to an actual portfolio tool:

- `bought`/`sold` record real share counts and prices per ticker (weighted-average cost, tracking only — the bot never places trades)
- `portfolio` now shows live shares, average cost, current price, and $/% P/L per position, plus a total value/P&L line
- Your morning `digest` opens with that same total portfolio value/P&L line when you have tracked positions
- `peek` now shows $/% change from the previous close, not just the raw price
- New `technicals TICKER` command: 50/200-day trend, RSI-14 (overbought/oversold), 52-week range, and annualized volatility

Everything above is informational context, not investment advice — see the note under [Commands](#commands).

---

## Features

- Add and manage a personal portfolio of stock tickers
- Get current price on demand with `peek`, including $/% change from the previous close
- Record real positions with `bought`/`sold` and see live shares, average cost, and unrealized $/% P/L per ticker and across your whole portfolio via `portfolio`
- Daily morning summary with per-user time/timezone settings, a portfolio value/P&L header for tracked positions, and AI-generated news summaries per ticker
- Real-time news alerts every 10 minutes when a new article drops for any stock you're tracking
- Technical snapshot per ticker — 50/200-day trend, RSI-14, 52-week range, and annualized volatility
- Telegram slash commands with a guided inline action menu
- Per-user summary time, timezone, and alert pause/resume settings
- Price threshold alerts for tracked or untracked tickers
- Earnings lookup for a ticker or your whole portfolio
- Analyst buy/hold/sell recommendation breakdowns
- Handles premium paywalled articles gracefully, no crashes, just a flag
- Per-user portfolio, positions, settings, article history, and alerts stored persistently in SQLite

---

## Tech Stack

| Tool | Purpose |
|------|---------|
| Python 3.12 | Core language |
| python-telegram-bot | Telegram bot framework and job scheduling |
| OpenAI (gpt-4o-mini) | News summarization and sentiment |
| yfinance | Stock prices and news data |
| SQLite | Persistent portfolio, settings, news history, and alert storage |

---

## Getting Started

### Prerequisites

- Python 3.12+
- A Telegram bot token (get one from [@BotFather](https://t.me/botfather))
- An OpenAI API key

### Setup

```bash
# Clone the repo
git clone https://github.com/dylanbanerjee/stock-bot.git
cd stock-bot

# Create and activate a virtual environment
python -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Optional: install test/dev dependencies
pip install -r requirements-dev.txt
```

Create a `.env` file in the root:

```env
TELEGRAM_BOT_TOKEN=your_bot_token_here
OPENAI_API_KEY=your_openai_key_here

# Optional: customize the morning summary time (defaults to 6:31 AM PST)
MORNING_SUMMARY_HOUR=6
MORNING_SUMMARY_MINUTE=31
LOG_LEVEL=INFO
```

### Run

```bash
python bot.py
```

You should see a log line saying the bot is running, with the default summary time and news alert interval.

---

## Commands

| Command | Description | Example |
|---------|-------------|---------|
| `start` | Open the guided action menu | |
| `menu` | Open guided action buttons for commands that need input | |
| `peek TICKER` | Get the current price of a stock | `peek AAPL` |
| `add TICKER [...]` | Add one or more stocks to your portfolio | `add AAPL TSLA MSFT` |
| `delete TICKER [...]` | Remove stocks from your portfolio | `delete TSLA` |
| `bought TICKER SHARES PRICE` | Record shares you bought (tracking only, not a trade) | `bought NVDA 5 150` |
| `sold TICKER SHARES [PRICE]` | Record shares you sold; shows realized P/L if you include a price | `sold NVDA 5 180` |
| `portfolio` | View your portfolio, with live P/L for anything you've recorded shares for | |
| `recentNews TICKER` | Get the latest news headline for a ticker | `recentNews NVDA` |
| `digest` | Send your portfolio summary now | |
| `earnings TICKER` | Get upcoming earnings date and estimates | `earnings AAPL` |
| `calendar` | Get earnings info for your portfolio | |
| `insight TICKER` | View analyst buy/sell/hold recommendations | `insight AMZN` |
| `technicals TICKER` | Trend (50/200-day), RSI-14, 52-week range, and volatility | `technicals AAPL` |
| `alert TICKER above\|below PRICE` | Create a one-shot price alert | `alert NVDA above 150` |
| `alerts` | View active price alerts | |
| `clearalert ID\|all` | Remove one or all active price alerts | `clearalert 3` |
| `settings` | View timezone, summary time, and alert state | |
| `settime HH:MM` | Set your daily summary time | `settime 07:00` |
| `settz TIMEZONE` | Set your timezone | `settz America/New_York` |
| `pausealerts` | Pause news and price push alerts | |
| `resumealerts` | Resume news and price push alerts | |
| `help` | List all available commands | |

The Telegram command menu only shows commands that work as one-tap actions, plus `/menu`. Commands that need extra input, such as `/peek`, `/add`, `/alert`, `/settime`, and `/settz`, still work when typed manually with arguments. They are also available through `/menu`, which opens guided buttons and prompts for the needed follow-up text.

`bought`/`sold` and `portfolio` track a single weighted-average cost per ticker, not individual tax lots — good for a running P/L estimate, not for tax reporting. This bot is informational only: `technicals` and the P/L figures are context, not buy/sell advice.

---

## Background Jobs

Three jobs run automatically once the bot is up.

**Morning Summary Dispatcher** (checks every minute)

Checks each user's local timezone and configured summary time. When a user is due, it grabs the top 3 news articles per stock and sends an AI-summarized digest with sentiment for every ticker in their portfolio. If the user has any tracked positions (via `bought`), the digest opens with a total portfolio value and P&L line. It also seeds the news cache and records articles in `news_history` so alerts do not duplicate the digest.

**News Alert Poller** (every 10 minutes)

Checks the latest article for every tracked ticker and compares it against the cache/history. If a new article shows up, it sends an alert to every user holding that ticker who has alerts enabled. First time a ticker is seen, it just seeds the cache without alerting. Premium articles are flagged with `[Premium]`.

**Price Alert Poller** (every 5 minutes)

Checks active price alerts and sends a one-shot Telegram alert when a ticker crosses the configured threshold.

---

## Project Structure

```
stock-bot/
├── bot.py           # Entry point, initializes app, registers handlers, starts polling
├── handlers.py      # Routes commands and processes user input
├── scheduler.py     # Background jobs: summaries, news alerts, and price alerts
├── database.py      # SQLite interface for portfolios, settings, history, alerts
├── stock_utils.py   # yfinance wrappers: prices, news, earnings, analyst recommendations
├── ai_utils.py      # OpenAI integration for summarization
├── broadcast.py     # Internal CLI to message all users (not a Telegram command)
├── tests/
│   ├── test_database.py
│   ├── test_handlers.py
│   ├── test_scheduler.py
│   ├── test_stock_utils.py
│   └── test_ai_utils.py
├── requirements.txt
├── requirements-dev.txt
└── .env             # API keys and schedule config (not tracked)
```

---

## Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `TELEGRAM_BOT_TOKEN` | Yes | | Bot token from @BotFather |
| `OPENAI_API_KEY` | Yes | | OpenAI API key for summarization |
| `MORNING_SUMMARY_HOUR` | No | `6` | Hour for the daily digest (24h) |
| `MORNING_SUMMARY_MINUTE` | No | `31` | Minute for the daily digest |
| `LOG_LEVEL` | No | `INFO` | Python logging level |

---

## Tests

```bash
pip install -r requirements-dev.txt
pytest tests/
```

---

## Why I Built This

I track a decent number of stocks and was tired of manually checking the news every morning before class. This just does it for me. The AI summaries are the main thing, instead of reading 3 articles per ticker, I get a one-paragraph summary with a clear sentiment signal. Saves maybe 20 minutes a day.
