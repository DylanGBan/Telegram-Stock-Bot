import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch


def async_run(coro):
    return asyncio.run(coro)


def make_context(users=None):
    context = MagicMock()
    context.bot.send_message = AsyncMock()
    return context


# --- morning_summary_job ---

@patch("scheduler.get_all_users", return_value=[])
def test_no_users_does_nothing(mock_users):
    from scheduler import morning_summary_job
    context = make_context()
    async_run(morning_summary_job(context))
    context.bot.send_message.assert_not_awaited()


@patch("scheduler.get_positions", return_value=[])
@patch("scheduler.summarize_news", return_value="Good outlook. Sentiment: Positive")
@patch("scheduler.get_news", return_value=[{"title": "Test news", "link": "", "summary": ""}])
@patch("scheduler.get_price", return_value="AAPL: $263.75")
@patch("scheduler.get_portfolio", return_value=["AAPL"])
@patch("scheduler.get_all_users", return_value=[1, 2])
@patch("scheduler.set_last_news")
@patch("scheduler.record_news_article", return_value=True)
def test_sends_message_to_each_user(mock_record, mock_cache, mock_users, mock_portfolio, mock_price, mock_news, mock_summary, mock_positions):
    from scheduler import morning_summary_job
    context = make_context()
    async_run(morning_summary_job(context))
    assert context.bot.send_message.await_count == 2


@patch("scheduler.get_positions", return_value=[])
@patch("scheduler.summarize_news", return_value="Good outlook. Sentiment: Positive")
@patch("scheduler.get_news", return_value=[{"title": "Earnings beat", "link": "", "summary": ""}])
@patch("scheduler.get_price", return_value="AAPL: $263.75")
@patch("scheduler.get_portfolio", return_value=["AAPL"])
@patch("scheduler.get_all_users", return_value=[1])
@patch("scheduler.set_last_news")
@patch("scheduler.record_news_article", return_value=True)
def test_message_contains_ticker_and_price(mock_record, mock_cache, mock_users, mock_portfolio, mock_price, mock_news, mock_summary, mock_positions):
    from scheduler import morning_summary_job
    context = make_context()
    async_run(morning_summary_job(context))
    sent_text = context.bot.send_message.call_args[1]["text"]
    assert "AAPL" in sent_text
    assert "$263.75" in sent_text


@patch("scheduler.get_positions", return_value=[])
@patch("scheduler.summarize_news", return_value="Summary")
@patch("scheduler.get_news", return_value=[])
@patch("scheduler.get_price", return_value="AAPL: $263.75")
@patch("scheduler.get_portfolio", return_value=["AAPL"])
@patch("scheduler.get_all_users", return_value=[1])
def test_send_failure_does_not_crash(mock_users, mock_portfolio, mock_price, mock_news, mock_summary, mock_positions):
    from scheduler import morning_summary_job
    context = make_context()
    context.bot.send_message.side_effect = Exception("Telegram error")
    async_run(morning_summary_job(context))  # should not raise


@patch("scheduler.get_portfolio", return_value=[])
@patch("scheduler.get_all_users", return_value=[1])
def test_user_with_empty_portfolio_skipped(mock_users, mock_portfolio):
    from scheduler import morning_summary_job
    context = make_context()
    async_run(morning_summary_job(context))
    context.bot.send_message.assert_not_awaited()


@patch("scheduler.get_portfolio_summary", return_value={
    "rows": [],
    "total_value": 1000.0,
    "total_cost": 800.0,
    "total_pl": 200.0,
    "total_pl_pct": 25.0,
})
@patch("scheduler.get_positions", return_value=[{"ticker": "AAPL", "shares": 5.0, "avg_cost": 160.0}])
@patch("scheduler.summarize_news", return_value="Summary")
@patch("scheduler.get_news", return_value=[])
@patch("scheduler.get_price", return_value="AAPL: $263.75")
@patch("scheduler.get_portfolio", return_value=["AAPL"])
@patch("scheduler.get_all_users", return_value=[1])
def test_digest_includes_portfolio_value_header(mock_users, mock_portfolio, mock_price, mock_news, mock_summary, mock_positions, mock_summary_calc):
    from scheduler import morning_summary_job
    context = make_context()
    async_run(morning_summary_job(context))
    sent_text = context.bot.send_message.call_args[1]["text"]
    assert "Portfolio value: $1,000.00" in sent_text
    assert "+$200.00" in sent_text


# --- price_alert_job ---

@patch("scheduler.mark_price_alert_triggered")
@patch("scheduler.get_numeric_price", return_value=251.0)
@patch("scheduler.get_user_settings", return_value={"alerts_enabled": True})
@patch("scheduler.get_active_price_alerts", return_value=[
    {"id": 3, "user_id": 1, "ticker": "AAPL", "direction": "above", "target_price": 250.0}
])
def test_price_alert_job_triggers(mock_alerts, mock_settings, mock_price, mock_mark):
    from scheduler import price_alert_job
    context = make_context()
    async_run(price_alert_job(context))
    mock_mark.assert_called_once_with(3)
    sent_text = context.bot.send_message.call_args[1]["text"]
    assert "AAPL" in sent_text
    assert "$251.00" in sent_text
