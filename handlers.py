from telegram import Update
from telegram.ext import ContextTypes

from database import add_ticker, remove_ticker, get_portfolio
from stock_utils import get_price, get_news, get_analyst_recs
from ai_utils import summarize_news

HELP_TEXT = (
    "Here's what I can do:\n\n"
    "peek TICKER — Current price of a stock\n"
    "  e.g. peek AAPL\n\n"
    "add TICKER [TICKER ...] — Add stock(s) to your morning summary\n"
    "  e.g. add AAPL TSLA MSFT\n\n"
    "delete TICKER [TICKER ...] — Remove stock(s) from your portfolio\n"
    "  e.g. delete AAPL\n\n"
    "recentNews TICKER — Latest news + AI summary for a stock\n"
    "  e.g. recentNews TSLA\n\n"
    "portfolio — Show all stocks in your morning summary\n\n"
    "insight TICKER — Analyst buy/sell/hold recommendations\n"
    "  e.g. insight GOOGL\n\n"
    "help — Show this message"
)


async def handle_peek(update: Update, args: list[str]):
    if not args:
        await update.message.reply_text("Usage: peek TICKER  (e.g. peek AAPL)")
        return
    result = get_price(args[0])
    await update.message.reply_text(result)


async def handle_add(update: Update, args: list[str]):
    if update.effective_user is None:
        return
    if not args:
        await update.message.reply_text("Usage: add TICKER [TICKER ...]  (e.g. add AAPL TSLA)")
        return
    user_id = update.effective_user.id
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
    await update.message.reply_text("\n".join(lines))


async def handle_delete(update: Update, args: list[str]):
    if update.effective_user is None:
        return
    if not args:
        await update.message.reply_text("Usage: delete TICKER [TICKER ...]  (e.g. delete AAPL)")
        return
    user_id = update.effective_user.id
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
    await update.message.reply_text("\n".join(lines))


async def handle_recent_news(update: Update, args: list[str]):
    if not args:
        await update.message.reply_text("Usage: recentNews TICKER  (e.g. recentNews TSLA)")
        return
    ticker = args[0]
    await update.message.reply_text(f"Fetching news for {ticker.upper()}...")
    articles = get_news(ticker, n=3)
    if not articles:
        await update.message.reply_text(f"No recent news found for {ticker.upper()}.")
        return
    summary = summarize_news(ticker, articles)
    links = "\n".join(f"• {a['title']}\n  {a['link']}" for a in articles if a.get("link"))
    response = f"{summary}\n\n--- Headlines ---\n{links}"
    await update.message.reply_text(response)


async def handle_portfolio(update: Update):
    if update.effective_user is None:
        return
    user_id = update.effective_user.id
    tickers = get_portfolio(user_id)
    if not tickers:
        await update.message.reply_text(
            "Your portfolio is empty. Use add TICKER to add stocks."
        )
    else:
        await update.message.reply_text(
            "Your morning summary portfolio:\n" + "\n".join(f"• {t}" for t in tickers)
        )


async def handle_insight(update: Update, args: list[str]):
    if not args:
        await update.message.reply_text("Usage: insight TICKER  (e.g. insight GOOGL)")
        return
    result = get_analyst_recs(args[0])
    await update.message.reply_text(result)


async def handle_help(update: Update):
    await update.message.reply_text(HELP_TEXT)


async def route_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message is None:
        return
    text = (update.message.text or "").strip()
    if not text:
        return

    parts = text.split()
    command = parts[0].lower()
    args = parts[1:]

    if command == "peek":
        await handle_peek(update, args)
    elif command == "add":
        await handle_add(update, args)
    elif command == "delete":
        await handle_delete(update, args)
    elif command in ("recentnews", "recentNews"):
        await handle_recent_news(update, args)
    elif command == "portfolio":
        await handle_portfolio(update)
    elif command == "insight":
        await handle_insight(update, args)
    elif command == "help":
        await handle_help(update)
    else:
        await update.message.reply_text(
            "Unknown command. Type help to see what I can do."
        )
