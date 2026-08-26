"""Internal tool to message every stock-bot user at once.

Not wired into bot.py/handlers.py and not reachable as a Telegram command --
run it by hand on the host (`python broadcast.py --message "..."`) when you
want to announce an update. Keeping it out of the Telegram command surface
means there's no per-user admin check to get wrong.
"""

import argparse
import asyncio
import logging
import os

from dotenv import load_dotenv
from telegram import Bot
from telegram.error import TelegramError

import database

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s: %(message)s")
# httpx/httpcore log the full request URL at INFO, which embeds the bot token.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)


async def broadcast(text: str) -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not set in your .env file.")

    users = database.get_all_users()
    if not users:
        logger.info("No users found in portfolios.db. Nothing to send.")
        return

    bot = Bot(token=token)
    sent, failed = 0, 0
    for user_id in users:
        try:
            await bot.send_message(chat_id=user_id, text=text)
            sent += 1
        except TelegramError:
            logger.exception("Failed to send broadcast to user_id=%s", user_id)
            failed += 1
    logger.info("Broadcast complete: %d sent, %d failed.", sent, failed)


def main():
    parser = argparse.ArgumentParser(
        description="Send a plain-text message to every stock-bot user. Internal use only."
    )
    parser.add_argument("--message", help="Message text to broadcast.")
    parser.add_argument("--file", help="Path to a text file containing the message.")
    args = parser.parse_args()

    if bool(args.message) == bool(args.file):
        parser.error("Provide exactly one of --message or --file.")

    if args.file:
        with open(args.file, "r", encoding="utf-8") as f:
            text = f.read().strip()
    else:
        text = args.message

    if not text:
        parser.error("Message text is empty.")

    asyncio.run(broadcast(text))


if __name__ == "__main__":
    main()
