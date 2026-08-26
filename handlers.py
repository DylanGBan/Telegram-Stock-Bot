import re

import pytz
from telegram import ForceReply, InlineKeyboardButton, InlineKeyboardMarkup, Message, Update
from telegram.ext import ContextTypes

from database import (
    add_price_alert,
    add_ticker,
    deactivate_all_price_alerts,
    deactivate_price_alert,
    get_portfolio,
    get_portfolio_with_positions,
    get_price_alerts_for_user,
    get_user_settings,
    record_buy,
    record_sell,
    remove_ticker,
    set_summary_time,
    set_user_alerts_enabled,
    set_user_timezone,
)
from stock_utils import (
    get_analyst_recs,
    get_earnings_info,
    get_news,
    get_portfolio_summary,
    get_price,
    get_technicals,
)

HELP_TEXT = (
    "Here's what I can do:\n\n"
    "menu — Open guided action buttons\n\n"
    "peek TICKER — Current price of a stock\n"
    "(e.g. peek AAPL)\n\n"
    "add TICKER [TICKER ...] — Add stock(s) to your morning summary\n"
    "(e.g. add AAPL TSLA MSFT)\n\n"
    "delete TICKER [TICKER ...] — Remove stock(s) from your portfolio\n"
    "(e.g. delete AAPL)\n\n"
    "bought TICKER SHARES PRICE — Record shares you bought (tracking only)\n"
    "(e.g. bought NVDA 5 150)\n\n"
    "sold TICKER SHARES [PRICE] — Record shares you sold\n"
    "(e.g. sold NVDA 5 150)\n\n"
    "recentNews TICKER — Latest news headline for a stock\n"
    "(e.g. recentNews TSLA)\n\n"
    "portfolio — Show your stocks, with live P/L for any you've recorded shares for\n\n"
    "insight TICKER — Analyst buy/sell/hold recommendations\n"
    "(e.g. insight GOOGL)\n\n"
    "technicals TICKER — Trend, RSI, and volatility snapshot\n"
    "(e.g. technicals AAPL)\n\n"
    "earnings TICKER — Upcoming earnings date and estimates\n"
    "(e.g. earnings AAPL)\n\n"
    "calendar — Upcoming earnings for your portfolio\n\n"
    "alert TICKER above|below PRICE — Create a price alert\n"
    "(e.g. alert NVDA above 150)\n\n"
    "alerts — Show active price alerts\n\n"
    "clearalert ID|all — Remove price alerts\n"
    "(e.g. clearalert 3)\n\n"
    "settings — Show your summary and alert settings\n\n"
    "settime HH:MM — Set your daily summary time\n"
    "(e.g. settime 07:00)\n\n"
    "settz TIMEZONE — Set your timezone\n"
    "(e.g. settz America/New_York)\n\n"
    "pausealerts / resumealerts — Disable or enable push alerts\n\n"
    "digest — Send your portfolio summary now\n\n"
    "help — List all available commands\n\n"
)

GUIDED_ACTIONS = {
    "peek": {
        "prompt": "Which ticker do you want to check?",
        "placeholder": "AAPL",
    },
    "add": {
        "prompt": "Which ticker symbols should I add to your portfolio?",
        "placeholder": "AAPL TSLA MSFT",
    },
    "delete": {
        "prompt": "Which ticker symbols should I remove from your portfolio?",
        "placeholder": "AAPL",
    },
    "bought": {
        "prompt": "Which ticker did you buy, how many shares, and at what price? Format: TICKER SHARES PRICE",
        "placeholder": "NVDA 5 150",
    },
    "sold": {
        "prompt": "Which ticker did you sell and how many shares? Price is optional. Format: TICKER SHARES [PRICE]",
        "placeholder": "NVDA 5 150",
    },
    "recentnews": {
        "prompt": "Which ticker do you want news for?",
        "placeholder": "TSLA",
    },
    "insight": {
        "prompt": "Which ticker do you want analyst recommendations for?",
        "placeholder": "GOOGL",
    },
    "technicals": {
        "prompt": "Which ticker do you want a trend/RSI/volatility snapshot for?",
        "placeholder": "AAPL",
    },
    "earnings": {
        "prompt": "Which ticker do you want earnings info for?",
        "placeholder": "AAPL",
    },
    "alert": {
        "prompt": "Send the alert in this format: TICKER above|below PRICE",
        "placeholder": "NVDA above 150",
    },
    "clearalert": {
        "prompt": "Which alert ID should I clear? Send a number, or all.",
        "placeholder": "3",
    },
    "settime": {
        "prompt": "What time should I send your daily summary?",
        "placeholder": "07:00",
    },
    "settz": {
        "prompt": "Which timezone should I use?",
        "placeholder": "America/New_York",
    },
}

MENU_ACTIONS = [
    [("Quote", "peek"), ("News", "recentnews")],
    [("Add", "add"), ("Delete", "delete")],
    [("Bought", "bought"), ("Sold", "sold")],
    [("Insight", "insight"), ("Technicals", "technicals")],
    [("Earnings", "earnings")],
    [("Set Alert", "alert"), ("Clear Alert", "clearalert")],
    [("Portfolio", "portfolio"), ("Alerts", "alerts")],
    [("Digest", "digest"), ("Calendar", "calendar")],
    [("Settings", "settings"), ("Summary Time", "settime")],
    [("Timezone", "settz")],
]


def _user_data(context: ContextTypes.DEFAULT_TYPE) -> dict:
    data = getattr(context, "user_data", None)
    return data if isinstance(data, dict) else {}


async def prompt_for_action(message: Message, context: ContextTypes.DEFAULT_TYPE, action: str):
    config = GUIDED_ACTIONS[action]
    _user_data(context)["pending_action"] = action
    await message.reply_text(
        config["prompt"],
        reply_markup=ForceReply(
            selective=True,
            input_field_placeholder=config["placeholder"],
        ),
    )


async def handle_menu(message: Message):
    keyboard = [
        [
            InlineKeyboardButton(label, callback_data=f"menu:{action}")
            for label, action in row
        ]
        for row in MENU_ACTIONS
    ]
    await message.reply_text(
        "Choose an action:",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def handle_peek(message: Message, args: list[str]):
    if not args:
        await message.reply_text("Usage: peek TICKER  (e.g. peek AAPL)")
        return
    result = get_price(args[0])
    await message.reply_text(result)


async def handle_add(message: Message, user_id: int, args: list[str]):
    if not args:
        await message.reply_text("Usage: add TICKER [TICKER ...]  (e.g. add AAPL TSLA)")
        return
    added, already = [], []
    for ticker in args:
        if add_ticker(user_id, ticker):
            added.append(ticker.upper())
        else:
            already.append(ticker.upper())

    lines = []
    if added:
        lines.append(f"Added to your portfolio: {', '.join(added)}")
    if already:
        lines.append(f"Already in your portfolio: {', '.join(already)}")
    await message.reply_text("\n".join(lines))


async def handle_delete(message: Message, user_id: int, args: list[str]):
    if not args:
        await message.reply_text("Usage: delete TICKER [TICKER ...]  (e.g. delete AAPL)")
        return
    removed, not_found = [], []
    for ticker in args:
        if remove_ticker(user_id, ticker):
            removed.append(ticker.upper())
        else:
            not_found.append(ticker.upper())

    lines = []
    if removed:
        lines.append(f"Removed from your portfolio: {', '.join(removed)}")
    if not_found:
        lines.append(f"Not found in your portfolio: {', '.join(not_found)}")
    await message.reply_text("\n".join(lines))


async def handle_recent_news(message: Message, args: list[str]):
    if not args:
        await message.reply_text("Usage: recentNews TICKER  (e.g. recentNews TSLA)")
        return

    ticker = args[0].upper()
    await message.reply_text(f"Fetching news for {ticker}...")

    articles = get_news(ticker, n=1)
    if not articles:
        await message.reply_text(f"No recent news found for {ticker}.")
        return

    article = articles[0]
    title = article.get("title", "No title")
    link = article.get("link", "")
    is_premium = article.get("is_premium", False)

    if is_premium:
        reply = f"[Premium article] {title}\n{link}" if link else f"[Premium article] {title}"
    else:
        reply = f"{title}\n{link}" if link else title
    await message.reply_text(reply)


async def handle_portfolio(message: Message, user_id: int):
    holdings = get_portfolio_with_positions(user_id)
    if not holdings:
        await message.reply_text("Your portfolio is empty. Use add TICKER to add stocks.")
        return

    positions = [h for h in holdings if h.get("shares")]
    summary = get_portfolio_summary(positions) if positions else None
    rows_by_ticker = {row["ticker"]: row for row in summary["rows"]} if summary else {}

    lines = ["Your portfolio:"]
    for holding in holdings:
        ticker = holding["ticker"]
        row = rows_by_ticker.get(ticker)
        if row is None:
            lines.append(f"• {ticker}")
        elif row["price"] is None:
            lines.append(f"• {ticker} — {row['shares']:g} sh @ ${row['avg_cost']:,.2f} avg (price unavailable)")
        else:
            sign = "+" if row["pl"] >= 0 else ""
            lines.append(
                f"• {ticker} — {row['shares']:g} sh @ ${row['avg_cost']:,.2f} avg "
                f"→ ${row['price']:,.2f} ({sign}{row['pl_pct']:.2f}%, {sign}${row['pl']:,.2f})"
            )

    if summary and summary["total_cost"] > 0:
        sign = "+" if summary["total_pl"] >= 0 else ""
        lines.append("")
        lines.append(
            f"Total value: ${summary['total_value']:,.2f}  |  "
            f"P/L: {sign}${summary['total_pl']:,.2f} ({sign}{summary['total_pl_pct']:.2f}%)"
        )

    await message.reply_text("\n".join(lines))


async def handle_bought(message: Message, user_id: int, args: list[str]):
    if len(args) != 3:
        await message.reply_text("Usage: bought TICKER SHARES PRICE  (e.g. bought NVDA 5 150)")
        return
    ticker = args[0].upper()
    try:
        shares = float(args[1])
        price = float(args[2].replace("$", "").replace(",", ""))
    except ValueError:
        await message.reply_text("Shares and price must be numbers, like bought NVDA 5 150.")
        return
    if shares <= 0 or price <= 0:
        await message.reply_text("Shares and price must be greater than 0.")
        return

    add_ticker(user_id, ticker)
    position = record_buy(user_id, ticker, shares, price)
    await message.reply_text(
        f"Recorded: {shares:g} {ticker} @ ${price:,.2f} (tracking only, not a trade).\n"
        f"Position: {position['shares']:g} sh @ ${position['avg_cost']:,.2f} avg cost."
    )


async def handle_sold(message: Message, user_id: int, args: list[str]):
    if len(args) not in (2, 3):
        await message.reply_text("Usage: sold TICKER SHARES [PRICE]  (e.g. sold NVDA 5 150)")
        return
    ticker = args[0].upper()
    try:
        shares = float(args[1])
    except ValueError:
        await message.reply_text("Shares must be a number, like sold NVDA 5.")
        return
    if shares <= 0:
        await message.reply_text("Shares must be greater than 0.")
        return

    price = None
    if len(args) == 3:
        try:
            price = float(args[2].replace("$", "").replace(",", ""))
        except ValueError:
            await message.reply_text("Price must be a number, like sold NVDA 5 150.")
            return
        if price <= 0:
            await message.reply_text("Price must be greater than 0.")
            return

    result = record_sell(user_id, ticker, shares)
    if result is None:
        await message.reply_text(f"You don't have {shares:g} tracked shares of {ticker} to sell.")
        return

    lines = [f"Recorded: sold {shares:g} {ticker} (tracking only, not a trade)."]
    if price is not None:
        realized = shares * (price - (result["avg_cost"] or 0))
        sign = "+" if realized >= 0 else ""
        lines.append(
            f"Realized P/L: {sign}${realized:,.2f} "
            f"(avg cost ${result['avg_cost']:,.2f}/sh, sold @ ${price:,.2f}/sh)"
        )
    if result["remaining_shares"] > 0:
        lines.append(f"Remaining position: {result['remaining_shares']:g} sh @ ${result['avg_cost']:,.2f} avg.")
    else:
        lines.append("Position closed.")
    await message.reply_text("\n".join(lines))


async def handle_insight(message: Message, args: list[str]):
    if not args:
        await message.reply_text("Usage: insight TICKER  (e.g. insight GOOGL)")
        return
    result = get_analyst_recs(args[0])
    await message.reply_text(result)


async def handle_technicals(message: Message, args: list[str]):
    if not args:
        await message.reply_text("Usage: technicals TICKER  (e.g. technicals AAPL)")
        return
    await message.reply_text(get_technicals(args[0]))


async def handle_earnings(message: Message, args: list[str]):
    if not args:
        await message.reply_text("Usage: earnings TICKER  (e.g. earnings AAPL)")
        return
    await message.reply_text(get_earnings_info(args[0]))


async def handle_calendar(message: Message, user_id: int):
    tickers = get_portfolio(user_id)
    if not tickers:
        await message.reply_text("Your portfolio is empty. Use add TICKER to add stocks.")
        return
    sections = [get_earnings_info(ticker) for ticker in tickers]
    await message.reply_text("Portfolio earnings calendar:\n\n" + "\n\n".join(sections))


async def handle_settings(message: Message, user_id: int):
    settings = get_user_settings(user_id)
    alerts = "on" if settings["alerts_enabled"] else "off"
    await message.reply_text(
        "Your settings:\n"
        f"Timezone: {settings['timezone']}\n"
        f"Daily summary: {settings['summary_hour']:02d}:{settings['summary_minute']:02d}\n"
        f"Push alerts: {alerts}"
    )


async def handle_settime(message: Message, user_id: int, args: list[str]):
    if not args or not re.fullmatch(r"\d{1,2}:\d{2}", args[0]):
        await message.reply_text("Usage: settime HH:MM  (e.g. settime 07:00)")
        return
    hour_text, minute_text = args[0].split(":", 1)
    hour, minute = int(hour_text), int(minute_text)
    if hour > 23 or minute > 59:
        await message.reply_text("Use 24-hour time, from 00:00 to 23:59.")
        return
    set_summary_time(user_id, hour, minute)
    await message.reply_text(f"Daily summary time set to {hour:02d}:{minute:02d}.")


async def handle_settz(message: Message, user_id: int, args: list[str]):
    if not args:
        await message.reply_text("Usage: settz TIMEZONE  (e.g. settz America/New_York)")
        return
    tz_name = args[0]
    if tz_name not in pytz.all_timezones:
        await message.reply_text("Unknown timezone. Example: America/New_York")
        return
    set_user_timezone(user_id, tz_name)
    await message.reply_text(f"Timezone set to {tz_name}.")


async def handle_alert_toggle(message: Message, user_id: int, enabled: bool):
    set_user_alerts_enabled(user_id, enabled)
    await message.reply_text("Push alerts enabled." if enabled else "Push alerts paused.")


async def handle_alert(message: Message, user_id: int, args: list[str]):
    if len(args) != 3 or args[1].lower() not in ("above", "below"):
        await message.reply_text("Usage: alert TICKER above|below PRICE  (e.g. alert NVDA above 150)")
        return
    ticker = args[0].upper()
    direction = args[1].lower()
    try:
        target_price = float(args[2].replace("$", "").replace(",", ""))
    except ValueError:
        await message.reply_text("Price must be a number, like 150 or 150.50.")
        return
    if target_price <= 0:
        await message.reply_text("Price must be greater than 0.")
        return
    alert_id = add_price_alert(user_id, ticker, direction, target_price)
    await message.reply_text(f"Alert #{alert_id} set: {ticker} {direction} ${target_price:,.2f}.")


async def handle_alerts(message: Message, user_id: int):
    alerts = get_price_alerts_for_user(user_id)
    if not alerts:
        await message.reply_text("No active price alerts.")
        return
    lines = ["Active price alerts:"]
    for alert in alerts:
        lines.append(
            f"#{alert['id']} {alert['ticker']} {alert['direction']} ${float(alert['target_price']):,.2f}"
        )
    await message.reply_text("\n".join(lines))


async def handle_clearalert(message: Message, user_id: int, args: list[str]):
    if not args:
        await message.reply_text("Usage: clearalert ID|all  (e.g. clearalert 3)")
        return
    if args[0].lower() == "all":
        count = deactivate_all_price_alerts(user_id)
        await message.reply_text(f"Cleared {count} active price alert(s).")
        return
    try:
        alert_id = int(args[0])
    except ValueError:
        await message.reply_text("Alert ID must be a number, or use clearalert all.")
        return
    if deactivate_price_alert(user_id, alert_id):
        await message.reply_text(f"Cleared alert #{alert_id}.")
    else:
        await message.reply_text(f"No active alert #{alert_id} found.")


async def handle_digest(message: Message, user_id: int, context: ContextTypes.DEFAULT_TYPE):
    from scheduler import send_morning_summary_to_user

    sent = await send_morning_summary_to_user(context, user_id)
    if not sent:
        await message.reply_text("Your portfolio is empty. Use add TICKER to add stocks.")


async def handle_help(message: Message):
    await message.reply_text(HELP_TEXT)


async def dispatch_command(
    command: str,
    args: list[str],
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    *,
    prompt_on_missing: bool = False,
):
    if update.message is None:
        return
    await dispatch_action(
        command,
        args,
        update.message,
        update.effective_user.id if update.effective_user else None,
        context,
        prompt_on_missing=prompt_on_missing,
    )


async def dispatch_action(
    command: str,
    args: list[str],
    message: Message,
    user_id: int | None,
    context: ContextTypes.DEFAULT_TYPE,
    *,
    prompt_on_missing: bool = False,
):

    if prompt_on_missing and not args and command in GUIDED_ACTIONS:
        await prompt_for_action(message, context, command)
        return

    if command == "menu":
        await handle_menu(message)
    elif command == "peek":
        await handle_peek(message, args)
    elif command == "add":
        if user_id is None:
            return
        await handle_add(message, user_id, args)
    elif command == "delete":
        if user_id is None:
            return
        await handle_delete(message, user_id, args)
    elif command == "bought":
        if user_id is None:
            return
        await handle_bought(message, user_id, args)
    elif command == "sold":
        if user_id is None:
            return
        await handle_sold(message, user_id, args)
    elif command == "recentnews":
        await handle_recent_news(message, args)
    elif command == "portfolio":
        if user_id is None:
            return
        await handle_portfolio(message, user_id)
    elif command == "insight":
        await handle_insight(message, args)
    elif command == "technicals":
        await handle_technicals(message, args)
    elif command == "earnings":
        await handle_earnings(message, args)
    elif command == "calendar":
        if user_id is None:
            return
        await handle_calendar(message, user_id)
    elif command == "settings":
        if user_id is None:
            return
        await handle_settings(message, user_id)
    elif command == "settime":
        if user_id is None:
            return
        await handle_settime(message, user_id, args)
    elif command == "settz":
        if user_id is None:
            return
        await handle_settz(message, user_id, args)
    elif command == "pausealerts":
        if user_id is None:
            return
        await handle_alert_toggle(message, user_id, False)
    elif command == "resumealerts":
        if user_id is None:
            return
        await handle_alert_toggle(message, user_id, True)
    elif command == "alert":
        if user_id is None:
            return
        await handle_alert(message, user_id, args)
    elif command == "alerts":
        if user_id is None:
            return
        await handle_alerts(message, user_id)
    elif command == "clearalert":
        if user_id is None:
            return
        await handle_clearalert(message, user_id, args)
    elif command == "digest":
        if user_id is None:
            return
        await handle_digest(message, user_id, context)
    elif command == "help":
        await handle_help(message)
    else:
        await message.reply_text("Unknown command. Type help to see what I can do.")


async def route_pending_action(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str) -> bool:
    action = _user_data(context).pop("pending_action", None)
    if not action:
        return False

    if text.lower() == "cancel":
        await update.message.reply_text("Canceled.")
        return True

    args = text.split()
    if args and args[0].lower() == action:
        args = args[1:]
    await dispatch_command(action, args, update, context)
    return True


async def route_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message is None:
        return
    message = update.message
    text = (message.text or "").strip()
    if not text:
        return

    if await route_pending_action(update, context, text):
        return

    parts = text.split()
    command = parts[0].lower()
    args = parts[1:]

    await dispatch_command(command, args, update, context, prompt_on_missing=True)


async def route_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message is None or update.effective_user is None:
        return
    message = update.message
    command = (message.text or "").split()[0].removeprefix("/").split("@")[0].lower()
    args = list(context.args or [])

    if command == "start":
        await handle_menu(message)
        return

    await dispatch_command(command, args, update, context, prompt_on_missing=True)


async def route_menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query is None or query.message is None:
        return

    await query.answer()
    data = query.data or ""
    if not data.startswith("menu:"):
        return

    action = data.split(":", 1)[1]
    if action in GUIDED_ACTIONS:
        await prompt_for_action(query.message, context, action)
        return

    user_id = update.effective_user.id if update.effective_user else None
    await dispatch_action(action, [], query.message, user_id, context)
