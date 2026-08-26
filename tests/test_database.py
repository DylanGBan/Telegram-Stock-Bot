import sqlite3
import tempfile
import os
import pytest

# Patch DB_PATH before importing database module functions
import database


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    """Point database.DB_PATH at a fresh temp file for every test."""
    db_file = str(tmp_path / "test_portfolios.db")
    monkeypatch.setattr(database, "DB_PATH", db_file)
    database.init_db()
    return db_file


# --- init_db ---

def test_init_db_creates_table(temp_db):
    conn = sqlite3.connect(temp_db)
    tables = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='portfolios'"
    ).fetchone()
    conn.close()
    assert tables is not None, "portfolios table was not created"


# --- add_ticker ---

def test_add_ticker_returns_true_on_insert():
    assert database.add_ticker(1, "AAPL") is True


def test_add_ticker_returns_false_on_duplicate():
    database.add_ticker(1, "AAPL")
    assert database.add_ticker(1, "AAPL") is False


def test_add_ticker_uppercases_ticker(temp_db):
    database.add_ticker(1, "aapl")
    conn = sqlite3.connect(temp_db)
    row = conn.execute("SELECT ticker FROM portfolios WHERE user_id=1").fetchone()
    conn.close()
    assert row[0] == "AAPL"


def test_add_ticker_persists_to_db_file(temp_db):
    database.add_ticker(1, "AAPL")
    database.add_ticker(1, "TSLA")
    conn = sqlite3.connect(temp_db)
    count = conn.execute("SELECT COUNT(*) FROM portfolios").fetchone()[0]
    conn.close()
    assert count == 2


# --- get_portfolio ---

def test_get_portfolio_returns_sorted_tickers():
    database.add_ticker(1, "TSLA")
    database.add_ticker(1, "AAPL")
    assert database.get_portfolio(1) == ["AAPL", "TSLA"]


def test_get_portfolio_empty_for_unknown_user():
    assert database.get_portfolio(999) == []


def test_get_portfolio_isolated_per_user():
    database.add_ticker(1, "AAPL")
    database.add_ticker(2, "MSFT")
    assert database.get_portfolio(1) == ["AAPL"]
    assert database.get_portfolio(2) == ["MSFT"]


# --- remove_ticker ---

def test_remove_ticker_returns_true_when_found():
    database.add_ticker(1, "AAPL")
    assert database.remove_ticker(1, "AAPL") is True


def test_remove_ticker_returns_false_when_missing():
    assert database.remove_ticker(1, "AAPL") is False


def test_remove_ticker_actually_deletes_from_db(temp_db):
    database.add_ticker(1, "AAPL")
    database.remove_ticker(1, "AAPL")
    conn = sqlite3.connect(temp_db)
    row = conn.execute("SELECT * FROM portfolios WHERE user_id=1").fetchone()
    conn.close()
    assert row is None


# --- get_all_users ---

def test_get_all_users_returns_distinct():
    database.add_ticker(1, "AAPL")
    database.add_ticker(1, "TSLA")
    database.add_ticker(2, "MSFT")
    users = database.get_all_users()
    assert sorted(users) == [1, 2]


def test_get_all_users_empty_when_no_rows():
    assert database.get_all_users() == []


# --- user_settings ---

def test_user_settings_defaults_and_updates():
    settings = database.get_user_settings(1)
    assert settings["timezone"] == "America/Los_Angeles"
    assert settings["summary_hour"] == 6
    assert settings["summary_minute"] == 31
    assert settings["alerts_enabled"] is True

    database.set_summary_time(1, 7, 15)
    database.set_user_timezone(1, "America/New_York")
    database.set_user_alerts_enabled(1, False)
    database.mark_summary_sent(1, "2026-06-16")

    settings = database.get_user_settings(1)
    assert settings["timezone"] == "America/New_York"
    assert settings["summary_hour"] == 7
    assert settings["summary_minute"] == 15
    assert settings["alerts_enabled"] is False
    assert settings["last_summary_date"] == "2026-06-16"


# --- news_history ---

def test_record_news_article_dedupes_by_ticker_link_title():
    assert database.record_news_article("aapl", "http://x.com", "Headline") is True
    assert database.record_news_article("AAPL", "http://x.com", "Headline") is False
    history = database.get_recent_news_history("AAPL")
    assert len(history) == 1
    assert history[0]["title"] == "Headline"


# --- positions (buy/sell) ---

def test_record_buy_creates_position_and_adds_to_portfolio():
    position = database.record_buy(1, "nvda", 5.0, 100.0)
    assert position == {"shares": 5.0, "avg_cost": 100.0}
    assert database.get_portfolio(1) == ["NVDA"]


def test_record_buy_averages_cost_across_purchases():
    database.record_buy(1, "NVDA", 5.0, 100.0)
    position = database.record_buy(1, "NVDA", 5.0, 200.0)
    assert position["shares"] == 10.0
    assert position["avg_cost"] == 150.0


def test_get_positions_excludes_watchlist_only_tickers():
    database.add_ticker(1, "AAPL")
    database.record_buy(1, "NVDA", 5.0, 100.0)
    positions = database.get_positions(1)
    assert [p["ticker"] for p in positions] == ["NVDA"]


def test_get_portfolio_with_positions_includes_everything():
    database.add_ticker(1, "AAPL")
    database.record_buy(1, "NVDA", 5.0, 100.0)
    holdings = database.get_portfolio_with_positions(1)
    by_ticker = {h["ticker"]: h for h in holdings}
    assert by_ticker["AAPL"]["shares"] is None
    assert by_ticker["NVDA"]["shares"] == 5.0


def test_record_sell_reduces_shares():
    database.record_buy(1, "NVDA", 10.0, 100.0)
    result = database.record_sell(1, "NVDA", 4.0)
    assert result["remaining_shares"] == 6.0
    assert result["avg_cost"] == 100.0
    assert database.get_positions(1)[0]["shares"] == 6.0


def test_record_sell_full_position_clears_shares():
    database.record_buy(1, "NVDA", 10.0, 100.0)
    result = database.record_sell(1, "NVDA", 10.0)
    assert result["remaining_shares"] == 0.0
    assert database.get_positions(1) == []
    # Ticker stays on the watchlist after the position is closed.
    assert database.get_portfolio(1) == ["NVDA"]


def test_record_sell_returns_none_when_shares_insufficient():
    database.record_buy(1, "NVDA", 5.0, 100.0)
    assert database.record_sell(1, "NVDA", 10.0) is None


def test_record_sell_returns_none_for_untracked_ticker():
    assert database.record_sell(1, "NVDA", 1.0) is None


# --- price_alerts ---

def test_price_alert_lifecycle():
    alert_id = database.add_price_alert(1, "aapl", "above", 250)
    alerts = database.get_price_alerts_for_user(1)
    assert alerts[0]["id"] == alert_id
    assert alerts[0]["ticker"] == "AAPL"
    assert alerts[0]["direction"] == "above"
    assert alerts[0]["active"] is True

    active = database.get_active_price_alerts()
    assert active[0]["id"] == alert_id

    assert database.deactivate_price_alert(1, alert_id) is True
    assert database.get_price_alerts_for_user(1) == []
