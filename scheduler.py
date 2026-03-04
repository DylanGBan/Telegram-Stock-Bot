from telegram.ext import ContextTypes

from database import get_all_users, get_portfolio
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
            ai_summary = summarize_news(ticker, articles)
            sections.append(f"--- {ticker} ---\n{price}\n\n{ai_summary}")

        message = "Good morning! Here's your daily stock summary:\n\n" + "\n\n".join(sections)

        try:
            await context.bot.send_message(chat_id=user_id, text=message)
        except Exception as e:
            print(f"[scheduler] Failed to send morning summary to {user_id}: {e}")
