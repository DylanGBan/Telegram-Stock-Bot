import pandas as pd
import pytest
from unittest.mock import MagicMock, patch


# --- get_price ---

@patch("stock_utils.yf.Ticker")
def test_get_price_returns_formatted_string(mock_ticker_cls):
    mock_ticker_cls.return_value.fast_info.last_price = 263.75
    mock_ticker_cls.return_value.fast_info.previous_close = None
    from stock_utils import get_price
    assert get_price("AAPL") == "AAPL: $263.75"


@patch("stock_utils.yf.Ticker")
def test_get_price_includes_day_change(mock_ticker_cls):
    mock_ticker_cls.return_value.fast_info.last_price = 263.75
    mock_ticker_cls.return_value.fast_info.previous_close = 260.00
    from stock_utils import get_price
    assert get_price("AAPL") == "AAPL: $263.75 (+3.75, +1.44%)"


@patch("stock_utils.yf.Ticker")
def test_get_price_none_price(mock_ticker_cls):
    mock_ticker_cls.return_value.fast_info.last_price = None
    from stock_utils import get_price
    result = get_price("FAKE")
    assert "Could not find" in result


@patch("stock_utils.yf.Ticker")
def test_get_price_handles_exception(mock_ticker_cls):
    mock_ticker_cls.side_effect = Exception("network error")
    from stock_utils import get_price
    result = get_price("AAPL")
    assert "Error fetching price" in result


@patch("stock_utils.yf.Ticker")
def test_get_numeric_price_returns_float(mock_ticker_cls):
    mock_ticker_cls.return_value.fast_info.last_price = 263.75
    from stock_utils import get_numeric_price
    assert get_numeric_price("AAPL") == 263.75


# --- get_news ---

@patch("stock_utils.yf.Ticker")
def test_get_news_returns_articles(mock_ticker_cls):
    mock_ticker_cls.return_value.news = [
        {"content": {"title": "Apple hits record", "canonicalUrl": {"url": "http://a.com"}, "summary": "Big day"}},
        {"content": {"title": "AAPL earnings", "canonicalUrl": {"url": "http://b.com"}, "summary": "Strong quarter"}},
    ]
    from stock_utils import get_news
    articles = get_news("AAPL", n=2)
    assert len(articles) == 2
    assert articles[0]["title"] == "Apple hits record"
    assert articles[0]["link"] == "http://a.com"


@patch("stock_utils.yf.Ticker")
def test_get_news_respects_n_limit(mock_ticker_cls):
    mock_ticker_cls.return_value.news = [
        {"content": {"title": f"Article {i}", "canonicalUrl": {"url": f"http://{i}.com"}, "summary": ""}}
        for i in range(5)
    ]
    from stock_utils import get_news
    assert len(get_news("AAPL", n=2)) == 2


@patch("stock_utils.yf.Ticker")
def test_get_news_returns_empty_on_exception(mock_ticker_cls):
    mock_ticker_cls.side_effect = Exception("fail")
    from stock_utils import get_news
    assert get_news("AAPL") == []


@patch("stock_utils.yf.Ticker")
def test_get_news_empty_news_list(mock_ticker_cls):
    mock_ticker_cls.return_value.news = []
    from stock_utils import get_news
    assert get_news("AAPL") == []


# --- get_analyst_recs ---

@patch("stock_utils.yf.Ticker")
def test_get_analyst_recs_formats_correctly(mock_ticker_cls):
    df = pd.DataFrame([
        {"period": "0m", "strongBuy": 5, "buy": 20, "hold": 10, "sell": 1, "strongSell": 0},
    ])
    mock_ticker_cls.return_value.recommendations = df
    from stock_utils import get_analyst_recs
    result = get_analyst_recs("AAPL")
    assert "Analyst Recommendations" in result
    assert "AAPL" in result
    assert "This Month" in result
    assert "Strong Buy:" in result
    assert "5" in result
    assert "This month's recommendation: Buy (20 analysts)" in result


@patch("stock_utils.yf.Ticker")
def test_get_analyst_recs_empty_df(mock_ticker_cls):
    mock_ticker_cls.return_value.recommendations = pd.DataFrame()
    from stock_utils import get_analyst_recs
    result = get_analyst_recs("AAPL")
    assert "No analyst recommendations" in result


@patch("stock_utils.yf.Ticker")
def test_get_analyst_recs_none(mock_ticker_cls):
    mock_ticker_cls.return_value.recommendations = None
    from stock_utils import get_analyst_recs
    result = get_analyst_recs("AAPL")
    assert "No analyst recommendations" in result


@patch("stock_utils.yf.Ticker")
def test_get_analyst_recs_handles_exception(mock_ticker_cls):
    mock_ticker_cls.side_effect = Exception("fail")
    from stock_utils import get_analyst_recs
    result = get_analyst_recs("AAPL")
    assert "Error fetching analyst" in result


# --- get_earnings_info ---

@patch("stock_utils.yf.Ticker")
def test_get_earnings_info_formats_calendar(mock_ticker_cls):
    mock_ticker_cls.return_value.get_calendar.return_value = {
        "Earnings Date": ["2026-07-30"],
        "Earnings Average": 2.5,
        "Earnings Low": 2.3,
        "Earnings High": 2.7,
        "Revenue Average": 1000000000,
    }
    from stock_utils import get_earnings_info
    result = get_earnings_info("AAPL")
    assert "Earnings — AAPL" in result
    assert "2026-07-30" in result
    assert "EPS estimate: 2.5" in result


@patch("stock_utils.yf.Ticker")
def test_get_earnings_info_handles_exception(mock_ticker_cls):
    mock_ticker_cls.side_effect = Exception("fail")
    from stock_utils import get_earnings_info
    result = get_earnings_info("AAPL")
    assert "Error fetching earnings" in result


# --- get_technicals ---

def _history_df(n=60, start=100.0, step=0.5):
    dates = pd.date_range("2025-01-01", periods=n, freq="D")
    closes = [start + i * step for i in range(n)]
    return pd.DataFrame(
        {"Close": closes, "High": [c + 1 for c in closes], "Low": [c - 1 for c in closes]},
        index=dates,
    )


@patch("stock_utils.get_numeric_price", return_value=110.0)
@patch("stock_utils.yf.Ticker")
def test_get_technicals_formats_uptrend(mock_ticker_cls, mock_price):
    mock_ticker_cls.return_value.history.return_value = _history_df()
    from stock_utils import get_technicals
    result = get_technicals("AAPL")
    assert "Technicals — AAPL" in result
    assert "Price: $110.00" in result
    assert "50-day SMA" in result
    assert "RSI (14)" in result
    assert "52-week range" in result
    assert "Annualized volatility" in result
    assert "Not investment advice" in result


@patch("stock_utils.yf.Ticker")
def test_get_technicals_insufficient_history(mock_ticker_cls):
    mock_ticker_cls.return_value.history.return_value = _history_df(n=3)
    from stock_utils import get_technicals
    result = get_technicals("AAPL")
    assert "Not enough price history" in result


@patch("stock_utils.yf.Ticker")
def test_get_technicals_empty_history(mock_ticker_cls):
    mock_ticker_cls.return_value.history.return_value = pd.DataFrame()
    from stock_utils import get_technicals
    result = get_technicals("AAPL")
    assert "Not enough price history" in result


@patch("stock_utils.yf.Ticker")
def test_get_technicals_handles_exception(mock_ticker_cls):
    mock_ticker_cls.side_effect = Exception("fail")
    from stock_utils import get_technicals
    result = get_technicals("AAPL")
    assert "Error fetching technicals" in result


# --- get_portfolio_summary ---

@patch("stock_utils.get_numeric_price", return_value=200.0)
def test_get_portfolio_summary_computes_pl(mock_price):
    from stock_utils import get_portfolio_summary
    positions = [{"ticker": "AAPL", "shares": 10.0, "avg_cost": 150.0}]
    summary = get_portfolio_summary(positions)
    assert summary["total_value"] == 2000.0
    assert summary["total_cost"] == 1500.0
    assert summary["total_pl"] == 500.0
    assert summary["rows"][0]["pl_pct"] == pytest.approx(33.333, rel=1e-3)


@patch("stock_utils.get_numeric_price", return_value=None)
def test_get_portfolio_summary_handles_missing_price(mock_price):
    from stock_utils import get_portfolio_summary
    positions = [{"ticker": "FAKE", "shares": 5.0, "avg_cost": 10.0}]
    summary = get_portfolio_summary(positions)
    assert summary["rows"][0]["price"] is None
    assert summary["total_value"] == 0.0
