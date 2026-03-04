from telegram import Message, Update
from telegram.ext import ContextTypes

from database import add_ticker, remove_ticker, get_portfolio
from stock_utils import get_price, get_news, get_analyst_recs

HELP_TEXT = (
    "Here's what I can do:\n\n"
    "peek TICKER — Current price of a stock\n"
    "(e.g. peek AAPL)\n\n"
    "add TICKER [TICKER ...] — Add stock(s) to your morning summary\n"
    "(e.g. add AAPL TSLA MSFT)\n\n"
    "delete TICKER [TICKER ...] — Remove stock(s) from your portfolio\n"
    "(e.g. delete AAPL)\n\n"
    "recentNews TICKER — Latest news headline for a stock\n"
    "(e.g. recentNews TSLA)\n\n"
    "portfolio — Show all stocks in your morning summary\n\n"
    "insight TICKER — Analyst buy/sell/hold recommendations\n"
    "(e.g. insight GOOGL)\n\n"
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
    tickers = get_portfolio(user_id)
    if not tickers:
        await message.reply_text("Your portfolio is empty. Use add TICKER to add stocks.")
    else:
        await message.reply_text(
            "Your morning summary portfolio:\n" + "\n".join(f"• {t}" for t in tickers)
        )


async def handle_insight(message: Message, args: list[str]):
    if not args:
        await message.reply_text("Usage: insight TICKER  (e.g. insight GOOGL)")
        return
    result = get_analyst_recs(args[0])
    await message.reply_text(result)


async def handle_help(message: Message):
    await message.reply_text(HELP_TEXT)


async def route_message(update: Update, _context: ContextTypes.DEFAULT_TYPE):
    if update.message is None:
        return
    message = update.message
    text = (message.text or "").strip()
    if not text:
        return

    parts = text.split()
    command = parts[0].lower()
    args = parts[1:]

    if command == "peek":
        await handle_peek(message, args)
    elif command == "add":
        if update.effective_user is None:
            return
        await handle_add(message, update.effective_user.id, args)
    elif command == "delete":
        if update.effective_user is None:
            return
        await handle_delete(message, update.effective_user.id, args)
    elif command in ("recentnews", "recentnews"):
        await handle_recent_news(message, args)
    elif command == "portfolio":
        if update.effective_user is None:
            return
        await handle_portfolio(message, update.effective_user.id)
    elif command == "insight":
        await handle_insight(message, args)
    elif command == "help":
        await handle_help(message)
    else:
        await message.reply_text("Unknown command. Type help to see what I can do.")
