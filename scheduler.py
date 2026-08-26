import datetime
import logging

import pytz
from telegram.ext import ContextTypes

from database import (
    DEFAULT_TIMEZONE,
    get_active_price_alerts,
    get_all_users,
    get_portfolio,
    get_positions,
    get_all_tickers,
    get_user_settings,
    get_users_for_ticker,
    get_last_news,
    mark_price_alert_triggered,
    mark_summary_sent,
    record_news_article,
    set_last_news,
)
from stock_utils import get_numeric_price, get_portfolio_summary, get_price, get_news
from ai_utils import summarize_news

logger = logging.getLogger(__name__)


async def send_morning_summary_to_user(context: ContextTypes.DEFAULT_TYPE, user_id: int) -> bool:
    tickers = get_portfolio(user_id)
    if not tickers:
        return False

    sections = []
    for ticker in tickers:
        price = get_price(ticker)
        articles = get_news(ticker, n=3)

        for article in articles:
            record_news_article(
                ticker,
                article.get("link", ""),
                article.get("title", "No title"),
                article.get("is_premium", False),
            )

        # Seed cache so news_alert_job doesn't duplicate morning summary articles
        if articles:
            top = articles[0]
            set_last_news(ticker, top.get("link", ""), top.get("title", ""))

        if articles and articles[0].get("is_premium"):
            article = articles[0]
            title = article.get("title", "No title")
            link = article.get("link", "")
            news_section = f"[Premium] {title}\n{link}" if link else f"[Premium] {title}"
        else:
            news_section = summarize_news(ticker, articles)

        sections.append(f"--- {ticker} ---\n{price}\n\n{news_section}")

    header = ""
    positions = get_positions(user_id)
    if positions:
        summary = get_portfolio_summary(positions)
        if summary["total_cost"] > 0:
            sign = "+" if summary["total_pl"] >= 0 else ""
            header = (
                f"Portfolio value: ${summary['total_value']:,.2f}  |  "
                f"P/L: {sign}${summary['total_pl']:,.2f} ({sign}{summary['total_pl_pct']:.2f}%)\n\n"
            )

    message = "Good morning! Here's your daily stock summary:\n\n" + header + "\n\n".join(sections)

    try:
        await context.bot.send_message(chat_id=user_id, text=message)
        return True
    except Exception:
        logger.exception("Failed to send morning summary", extra={"user_id": user_id})
        return False


async def morning_summary_job(context: ContextTypes.DEFAULT_TYPE):
    """Runs daily — sends each user an AI-powered summary of their portfolio stocks."""
    users = get_all_users()
    if not users:
        return

    for user_id in users:
        await send_morning_summary_to_user(context, user_id)


async def summary_dispatcher_job(context: ContextTypes.DEFAULT_TYPE):
    """Runs frequently and sends each user's summary at their configured local time."""
    now_utc = datetime.datetime.now(pytz.utc)
    for user_id in get_all_users():
        settings = get_user_settings(user_id)
        try:
            tz = pytz.timezone(settings["timezone"])
        except pytz.UnknownTimeZoneError:
            tz = pytz.timezone(DEFAULT_TIMEZONE)
        local_now = now_utc.astimezone(tz)
        local_date = local_now.date().isoformat()
        if settings["last_summary_date"] == local_date:
            continue
        if local_now.hour != settings["summary_hour"] or local_now.minute != settings["summary_minute"]:
            continue
        if await send_morning_summary_to_user(context, user_id):
            mark_summary_sent(user_id, local_date)


async def news_alert_job(context: ContextTypes.DEFAULT_TYPE):
    """Runs every 10 minutes — alerts users when a new top article is detected for any portfolio ticker."""
    tickers = get_all_tickers()
    for ticker in tickers:
        articles = get_news(ticker, n=1)
        if not articles:
            continue

        article = articles[0]
        current_link = article.get("link", "")
        current_title = article.get("title", "No title")
        is_premium = article.get("is_premium", False)

        cached = get_last_news(ticker)

        if cached is None:
            # First run for this ticker — seed the cache, don't alert
            set_last_news(ticker, current_link, current_title)
            record_news_article(ticker, current_link, current_title, is_premium)
            continue

        # Compare by link; fall back to title if link is empty
        if current_link:
            if current_link == cached["last_link"]:
                continue
        else:
            if current_title == cached["last_title"]:
                continue

        # New article detected — update cache and notify users
        if not record_news_article(ticker, current_link, current_title, is_premium):
            set_last_news(ticker, current_link, current_title)
            continue
        set_last_news(ticker, current_link, current_title)

        users = [
            user_id
            for user_id in get_users_for_ticker(ticker)
            if get_user_settings(user_id)["alerts_enabled"]
        ]
        prefix = "[Premium] " if is_premium else ""
        if current_link:
            msg = f"New {ticker} article:\n{prefix}{current_title}\n{current_link}"
        else:
            msg = f"New {ticker} article:\n{prefix}{current_title}"

        for user_id in users:
            try:
                await context.bot.send_message(chat_id=user_id, text=msg)
            except Exception:
                logger.exception("Failed to send news alert", extra={"user_id": user_id, "ticker": ticker})


async def price_alert_job(context: ContextTypes.DEFAULT_TYPE):
    """Runs periodically and notifies users when configured price thresholds are crossed."""
    price_cache: dict[str, float | None] = {}
    for alert in get_active_price_alerts():
        user_id = alert["user_id"]
        if not get_user_settings(user_id)["alerts_enabled"]:
            continue

        ticker = alert["ticker"]
        if ticker not in price_cache:
            price_cache[ticker] = get_numeric_price(ticker)
        price = price_cache[ticker]
        if price is None:
            continue

        target = float(alert["target_price"])
        direction = alert["direction"]
        triggered = (direction == "above" and price >= target) or (direction == "below" and price <= target)
        if not triggered:
            continue

        mark_price_alert_triggered(alert["id"])
        msg = f"Price alert #{alert['id']} triggered:\n{ticker} is ${price:,.2f}, {direction} ${target:,.2f}"
        try:
            await context.bot.send_message(chat_id=user_id, text=msg)
        except Exception:
            logger.exception("Failed to send price alert", extra={"user_id": user_id, "ticker": ticker})
