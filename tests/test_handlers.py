import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch


def async_run(coro):
    return asyncio.run(coro)


def make_message():
    msg = MagicMock()
    msg.reply_text = AsyncMock()
    return msg


def make_update(text="help", user_id=42):
    update = MagicMock()
    update.message = make_message()
    update.message.text = text
    update.effective_user = MagicMock()
    update.effective_user.id = user_id
    return update


def make_context(args=None, user_data=None):
    context = MagicMock()
    context.args = [] if args is None else args
    context.user_data = {} if user_data is None else user_data
    return context


def make_callback_update(data="menu:peek", user_id=42):
    update = MagicMock()
    update.message = None
    update.effective_user = MagicMock()
    update.effective_user.id = user_id
    update.callback_query = MagicMock()
    update.callback_query.data = data
    update.callback_query.answer = AsyncMock()
    update.callback_query.message = make_message()
    return update


# --- handle_peek ---

@patch("handlers.get_price", return_value="AAPL: $263.75")
def test_handle_peek_with_ticker(mock_price):
    from handlers import handle_peek
    msg = make_message()
    async_run(handle_peek(msg, ["AAPL"]))
    msg.reply_text.assert_awaited_once_with("AAPL: $263.75")


def test_handle_peek_no_args():
    from handlers import handle_peek
    msg = make_message()
    async_run(handle_peek(msg, []))
    call_text = msg.reply_text.call_args[0][0]
    assert "Usage:" in call_text


# --- handle_add ---

@patch("handlers.add_ticker", return_value=True)
def test_handle_add_new_ticker(mock_add):
    from handlers import handle_add
    msg = make_message()
    async_run(handle_add(msg, 1, ["AAPL"]))
    call_text = msg.reply_text.call_args[0][0]
    assert "Added" in call_text


@patch("handlers.add_ticker", return_value=False)
def test_handle_add_duplicate(mock_add):
    from handlers import handle_add
    msg = make_message()
    async_run(handle_add(msg, 1, ["AAPL"]))
    call_text = msg.reply_text.call_args[0][0]
    assert "Already" in call_text


def test_handle_add_no_args():
    from handlers import handle_add
    msg = make_message()
    async_run(handle_add(msg, 1, []))
    call_text = msg.reply_text.call_args[0][0]
    assert "Usage:" in call_text


# --- handle_delete ---

@patch("handlers.remove_ticker", return_value=True)
def test_handle_delete_removes(mock_rm):
    from handlers import handle_delete
    msg = make_message()
    async_run(handle_delete(msg, 1, ["AAPL"]))
    call_text = msg.reply_text.call_args[0][0]
    assert "Removed" in call_text


@patch("handlers.remove_ticker", return_value=False)
def test_handle_delete_not_found(mock_rm):
    from handlers import handle_delete
    msg = make_message()
    async_run(handle_delete(msg, 1, ["AAPL"]))
    call_text = msg.reply_text.call_args[0][0]
    assert "Not found" in call_text


def test_handle_delete_no_args():
    from handlers import handle_delete
    msg = make_message()
    async_run(handle_delete(msg, 1, []))
    call_text = msg.reply_text.call_args[0][0]
    assert "Usage:" in call_text


# --- handle_recent_news ---

def test_handle_recent_news_no_args():
    from handlers import handle_recent_news
    msg = make_message()
    async_run(handle_recent_news(msg, []))
    call_text = msg.reply_text.call_args[0][0]
    assert "Usage:" in call_text


@patch("handlers.get_news", return_value=[])
def test_handle_recent_news_no_articles(mock_news):
    from handlers import handle_recent_news
    msg = make_message()
    async_run(handle_recent_news(msg, ["AAPL"]))
    # first call is "Fetching...", second is "No recent news"
    last_call = msg.reply_text.call_args_list[-1][0][0]
    assert "No recent news" in last_call


@patch("handlers.get_news", return_value=[{"title": "Test", "link": "http://x.com", "summary": ""}])
def test_handle_recent_news_with_articles(mock_news):
    from handlers import handle_recent_news
    msg = make_message()
    async_run(handle_recent_news(msg, ["AAPL"]))
    last_call = msg.reply_text.call_args_list[-1][0][0]
    assert "Test" in last_call
    assert "http://x.com" in last_call


# --- handle_portfolio ---

@patch("handlers.get_portfolio_with_positions", return_value=[])
def test_handle_portfolio_empty(mock_portfolio):
    from handlers import handle_portfolio
    msg = make_message()
    async_run(handle_portfolio(msg, 1))
    call_text = msg.reply_text.call_args[0][0]
    assert "empty" in call_text


@patch("handlers.get_portfolio_with_positions", return_value=[
    {"ticker": "AAPL", "shares": None, "avg_cost": None},
    {"ticker": "TSLA", "shares": None, "avg_cost": None},
])
def test_handle_portfolio_with_stocks(mock_portfolio):
    from handlers import handle_portfolio
    msg = make_message()
    async_run(handle_portfolio(msg, 1))
    call_text = msg.reply_text.call_args[0][0]
    assert "AAPL" in call_text
    assert "TSLA" in call_text


@patch("handlers.get_portfolio_summary", return_value={
    "rows": [{
        "ticker": "AAPL", "shares": 10.0, "avg_cost": 150.0,
        "price": 200.0, "value": 2000.0, "cost": 1500.0, "pl": 500.0, "pl_pct": 33.33,
    }],
    "total_value": 2000.0,
    "total_cost": 1500.0,
    "total_pl": 500.0,
    "total_pl_pct": 33.33,
})
@patch("handlers.get_portfolio_with_positions", return_value=[
    {"ticker": "AAPL", "shares": 10.0, "avg_cost": 150.0},
])
def test_handle_portfolio_shows_position_pl(mock_portfolio, mock_summary):
    from handlers import handle_portfolio
    msg = make_message()
    async_run(handle_portfolio(msg, 1))
    call_text = msg.reply_text.call_args[0][0]
    assert "10 sh @ $150.00 avg" in call_text
    assert "+33.33%" in call_text
    assert "Total value: $2,000.00" in call_text


# --- handle_bought / handle_sold ---

@patch("handlers.record_buy", return_value={"shares": 5.0, "avg_cost": 150.0})
@patch("handlers.add_ticker", return_value=True)
def test_handle_bought_records_position(mock_add, mock_buy):
    from handlers import handle_bought
    msg = make_message()
    async_run(handle_bought(msg, 1, ["NVDA", "5", "150"]))
    mock_buy.assert_called_once_with(1, "NVDA", 5.0, 150.0)
    call_text = msg.reply_text.call_args[0][0]
    assert "Recorded: 5 NVDA @ $150.00" in call_text
    assert "not a trade" in call_text


def test_handle_bought_invalid_numbers():
    from handlers import handle_bought
    msg = make_message()
    async_run(handle_bought(msg, 1, ["NVDA", "x", "150"]))
    call_text = msg.reply_text.call_args[0][0]
    assert "must be numbers" in call_text


def test_handle_bought_wrong_arg_count():
    from handlers import handle_bought
    msg = make_message()
    async_run(handle_bought(msg, 1, ["NVDA", "5"]))
    call_text = msg.reply_text.call_args[0][0]
    assert "Usage:" in call_text


@patch("handlers.record_sell", return_value={"shares_sold": 5.0, "avg_cost": 150.0, "remaining_shares": 0.0})
def test_handle_sold_reports_realized_pl(mock_sell):
    from handlers import handle_sold
    msg = make_message()
    async_run(handle_sold(msg, 1, ["NVDA", "5", "180"]))
    mock_sell.assert_called_once_with(1, "NVDA", 5.0)
    call_text = msg.reply_text.call_args[0][0]
    assert "Realized P/L: +$150.00" in call_text
    assert "Position closed." in call_text


@patch("handlers.record_sell", return_value=None)
def test_handle_sold_insufficient_shares(mock_sell):
    from handlers import handle_sold
    msg = make_message()
    async_run(handle_sold(msg, 1, ["NVDA", "5"]))
    call_text = msg.reply_text.call_args[0][0]
    assert "don't have" in call_text


# --- handle_technicals ---

@patch("handlers.get_technicals", return_value="Technicals — AAPL\nPrice: $200.00")
def test_handle_technicals_with_ticker(mock_technicals):
    from handlers import handle_technicals
    msg = make_message()
    async_run(handle_technicals(msg, ["AAPL"]))
    msg.reply_text.assert_awaited_once_with("Technicals — AAPL\nPrice: $200.00")


def test_handle_technicals_no_args():
    from handlers import handle_technicals
    msg = make_message()
    async_run(handle_technicals(msg, []))
    call_text = msg.reply_text.call_args[0][0]
    assert "Usage:" in call_text


# --- handle_insight ---

@patch("handlers.get_analyst_recs", return_value="StrongBuy=5")
def test_handle_insight_with_ticker(mock_recs):
    from handlers import handle_insight
    msg = make_message()
    async_run(handle_insight(msg, ["AAPL"]))
    msg.reply_text.assert_awaited_once_with("StrongBuy=5")


def test_handle_insight_no_args():
    from handlers import handle_insight
    msg = make_message()
    async_run(handle_insight(msg, []))
    call_text = msg.reply_text.call_args[0][0]
    assert "Usage:" in call_text


# --- handle_earnings ---

@patch("handlers.get_earnings_info", return_value="Earnings — AAPL\nDate: 2026-07-30")
def test_handle_earnings_with_ticker(mock_earnings):
    from handlers import handle_earnings
    msg = make_message()
    async_run(handle_earnings(msg, ["AAPL"]))
    msg.reply_text.assert_awaited_once_with("Earnings — AAPL\nDate: 2026-07-30")


def test_handle_earnings_no_args():
    from handlers import handle_earnings
    msg = make_message()
    async_run(handle_earnings(msg, []))
    call_text = msg.reply_text.call_args[0][0]
    assert "Usage:" in call_text


# --- settings and alerts ---

@patch("handlers.get_user_settings", return_value={
    "timezone": "America/Los_Angeles",
    "summary_hour": 6,
    "summary_minute": 31,
    "alerts_enabled": True,
})
def test_handle_settings(mock_settings):
    from handlers import handle_settings
    msg = make_message()
    async_run(handle_settings(msg, 1))
    call_text = msg.reply_text.call_args[0][0]
    assert "America/Los_Angeles" in call_text
    assert "06:31" in call_text


@patch("handlers.set_summary_time")
def test_handle_settime_valid(mock_settime):
    from handlers import handle_settime
    msg = make_message()
    async_run(handle_settime(msg, 1, ["07:15"]))
    mock_settime.assert_called_once_with(1, 7, 15)
    call_text = msg.reply_text.call_args[0][0]
    assert "07:15" in call_text


@patch("handlers.add_price_alert", return_value=3)
def test_handle_alert_valid(mock_add_alert):
    from handlers import handle_alert
    msg = make_message()
    async_run(handle_alert(msg, 1, ["AAPL", "above", "250"]))
    mock_add_alert.assert_called_once_with(1, "AAPL", "above", 250.0)
    call_text = msg.reply_text.call_args[0][0]
    assert "Alert #3" in call_text


@patch("handlers.get_price_alerts_for_user", return_value=[
    {"id": 3, "ticker": "AAPL", "direction": "above", "target_price": 250.0}
])
def test_handle_alerts_with_active_alert(mock_alerts):
    from handlers import handle_alerts
    msg = make_message()
    async_run(handle_alerts(msg, 1))
    call_text = msg.reply_text.call_args[0][0]
    assert "#3 AAPL above $250.00" in call_text


# --- handle_help ---

def test_handle_help_contains_commands():
    from handlers import handle_help
    msg = make_message()
    async_run(handle_help(msg))
    call_text = msg.reply_text.call_args[0][0]
    for cmd in ["peek", "add", "delete", "portfolio", "insight", "help"]:
        assert cmd in call_text


# --- guided menu ---

def test_handle_menu_shows_inline_actions():
    from handlers import handle_menu
    msg = make_message()
    async_run(handle_menu(msg))
    call_kwargs = msg.reply_text.call_args.kwargs
    assert msg.reply_text.call_args.args[0] == "Choose an action:"
    assert call_kwargs["reply_markup"].inline_keyboard[0][0].callback_data == "menu:peek"


def test_route_command_prompts_for_missing_guided_args():
    from handlers import route_command
    update = make_update(text="/peek")
    context = make_context(args=[])
    async_run(route_command(update, context))
    assert context.user_data["pending_action"] == "peek"
    call_text = update.message.reply_text.call_args.args[0]
    assert "Which ticker" in call_text


@patch("handlers.get_price", return_value="AAPL: $263.75")
def test_route_message_uses_pending_action(mock_price):
    from handlers import route_message
    update = make_update(text="AAPL")
    context = make_context(user_data={"pending_action": "peek"})
    async_run(route_message(update, context))
    mock_price.assert_called_once_with("AAPL")
    assert "pending_action" not in context.user_data
    update.message.reply_text.assert_awaited_once_with("AAPL: $263.75")


def test_route_menu_callback_prompts_for_guided_action():
    from handlers import route_menu_callback
    update = make_callback_update(data="menu:alert")
    context = make_context()
    async_run(route_menu_callback(update, context))
    update.callback_query.answer.assert_awaited_once()
    assert context.user_data["pending_action"] == "alert"
    call_text = update.callback_query.message.reply_text.call_args.args[0]
    assert "TICKER above|below PRICE" in call_text


@patch("handlers.get_portfolio_with_positions", return_value=[
    {"ticker": "AAPL", "shares": None, "avg_cost": None},
])
def test_route_menu_callback_runs_direct_action(mock_portfolio):
    from handlers import route_menu_callback
    update = make_callback_update(data="menu:portfolio")
    context = make_context()
    async_run(route_menu_callback(update, context))
    update.callback_query.answer.assert_awaited_once()
    call_text = update.callback_query.message.reply_text.call_args.args[0]
    assert "AAPL" in call_text


# --- route_message ---

def test_route_message_none_message():
    from handlers import route_message
    update = MagicMock()
    update.message = None
    context = MagicMock()
    async_run(route_message(update, context))  # should not raise


def test_route_message_unknown_command():
    from handlers import route_message
    update = make_update(text="unknownxyz")
    context = MagicMock()
    async_run(route_message(update, context))
    call_text = update.message.reply_text.call_args[0][0]
    assert "Unknown command" in call_text


@patch("handlers.get_price", return_value="AAPL: $263.75")
def test_route_message_dispatches_peek(mock_price):
    from handlers import route_message
    update = make_update(text="peek AAPL")
    context = MagicMock()
    async_run(route_message(update, context))
    call_text = update.message.reply_text.call_args[0][0]
    assert "AAPL" in call_text


@patch("handlers.add_ticker", return_value=True)
def test_route_message_dispatches_add(mock_add):
    from handlers import route_message
    update = make_update(text="add AAPL")
    context = MagicMock()
    async_run(route_message(update, context))
    call_text = update.message.reply_text.call_args[0][0]
    assert "Added" in call_text


@patch("handlers.get_news", return_value=[])
def test_route_message_dispatches_recentnews(mock_news):
    from handlers import route_message
    update = make_update(text="recentNews AAPL")
    context = MagicMock()
    async_run(route_message(update, context))
    # first reply is "Fetching...", second is "No recent news"
    assert update.message.reply_text.await_count >= 1
