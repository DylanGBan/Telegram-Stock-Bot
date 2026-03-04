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

## Features

- Add and manage a personal portfolio of stock tickers
- Get current price on demand with `peek`
- Daily morning summary at 6:31 AM PST with AI-generated news summaries and sentiment per ticker
- Real-time news alerts every 10 minutes when a new article drops for any stock you're tracking
- Analyst buy/hold/sell recommendation breakdowns
- Handles premium paywalled articles gracefully, no crashes, just a flag
- Per-user portfolio stored persistently in SQLite

---

## Tech Stack

| Tool | Purpose |
|------|---------|
| Python 3.12 | Core language |
| python-telegram-bot | Telegram bot framework and job scheduling |
| OpenAI (gpt-4o-mini) | News summarization and sentiment |
| yfinance | Stock prices and news data |
| SQLite | Persistent portfolio and news cache storage |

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
```

Create a `.env` file in the root:

```env
TELEGRAM_BOT_TOKEN=your_bot_token_here
OPENAI_API_KEY=your_openai_key_here

# Optional: customize the morning summary time (defaults to 6:31 AM PST)
MORNING_SUMMARY_HOUR=6
MORNING_SUMMARY_MINUTE=31
```

### Run

```bash
python bot.py
```

You should see: `Bot is running. Morning summary scheduled at 6:31. News alerts every 10 min.`

---

## Commands

| Command | Description | Example |
|---------|-------------|---------|
| `peek TICKER` | Get the current price of a stock | `peek AAPL` |
| `add TICKER [...]` | Add one or more stocks to your portfolio | `add AAPL TSLA MSFT` |
| `delete TICKER [...]` | Remove stocks from your portfolio | `delete TSLA` |
| `portfolio` | View your current portfolio | |
| `recentNews TICKER` | Get the latest news headline for a ticker | `recentNews NVDA` |
| `insight TICKER` | View analyst buy/sell/hold recommendations | `insight AMZN` |
| `help` | List all available commands | |

---

## Background Jobs

Two jobs run automatically once the bot is up.

**Morning Summary** (daily, 6:31 AM PST by default)

Fetches every ticker in the database, grabs the top 3 news articles per stock, and sends each user an AI-summarized digest with sentiment for every ticker in their portfolio. It also seeds the news cache at this point so the alert system knows what's already been seen.

**News Alert Poller** (every 10 minutes)

Checks the latest article for every tracked ticker and compares it against the cache. If a new article shows up, it sends an alert to every user holding that ticker. First time a ticker is seen, it just seeds the cache without alerting. Premium articles are flagged with `[Premium]` and skipped by the summarizer.

---

## Project Structure

```
stock-bot/
├── bot.py           # Entry point, initializes app, registers handlers, starts polling
├── handlers.py      # Routes commands and processes user input
├── scheduler.py     # Background jobs: morning digest and 10-minute news alerts
├── database.py      # SQLite interface for portfolios and news cache
├── stock_utils.py   # yfinance wrappers: prices, news, analyst recommendations
├── ai_utils.py      # OpenAI integration for summarization
├── tests/
│   ├── test_database.py
│   ├── test_handlers.py
│   ├── test_scheduler.py
│   ├── test_stock_utils.py
│   └── test_ai_utils.py
├── requirements.txt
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

---

## Tests

```bash
pytest tests/
```

---

## Why I Built This

I track a decent number of stocks and was tired of manually checking the news every morning before class. This just does it for me. The AI summaries are the main thing, instead of reading 3 articles per ticker, I get a one-paragraph summary with a clear sentiment signal. Saves maybe 20 minutes a day.
