from telegram.ext import ContextTypes

from database import get_all_users, get_portfolio, get_all_tickers, get_users_for_ticker, get_last_news, set_last_news
from stock_utils import get_price, get_news
from ai_utils import summarize_news


async def morning_summary_job(context: ContextTypes.DEFAULT_TYPE):
    """Runs daily — sends each user an AI-powered summary of their portfolio stocks."""
    users = get_all_users()
    if not users:
        return

    for user_id in users:
        tickers = get_portfolio(user_id)
        if not tickers:
            continue

        sections = []
        for ticker in tickers:
            price = get_price(ticker)
            articles = get_news(ticker, n=3)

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

        message = "Good morning! Here's your daily stock summary:\n\n" + "\n\n".join(sections)

        try:
            await context.bot.send_message(chat_id=user_id, text=message)
        except Exception as e:
            print(f"[scheduler] Failed to send morning summary to {user_id}: {e}")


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

        cached = get_last_news(ticker)

        if cached is None:
            # First run for this ticker — seed the cache, don't alert
            set_last_news(ticker, current_link, current_title)
            continue

        # Compare by link; fall back to title if link is empty
        if current_link:
            if current_link == cached["last_link"]:
                continue
        else:
            if current_title == cached["last_title"]:
                continue

        # New article detected — update cache and notify users
        set_last_news(ticker, current_link, current_title)

        users = get_users_for_ticker(ticker)
        is_premium = article.get("is_premium", False)
        prefix = "[Premium] " if is_premium else ""
        if current_link:
            msg = f"New {ticker} article:\n{prefix}{current_title}\n{current_link}"
        else:
            msg = f"New {ticker} article:\n{prefix}{current_title}"

        for user_id in users:
            try:
                await context.bot.send_message(chat_id=user_id, text=msg)
            except Exception as e:
                print(f"[news_alert] Failed to notify {user_id} for {ticker}: {e}")
