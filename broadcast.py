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

# Dylan's Telegram user ID -- weekly maintenance reports go here (see
# MAINTENANCE.md). A constant, not a CLI argument, on purpose: a runbook
# typing out a raw numeric chat_id each week is one typo away from DMing a
# stranger. portfolios.db currently has multiple distinct users and none is
# marked as owner in any table, so this is the single source of truth.
OWNER_USER_ID = 8091723437


def _get_token() -> str:
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not set in your .env file.")
    return token


async def send_to(bot: Bot, user_id: int, text: str) -> bool:
    try:
        await bot.send_message(chat_id=user_id, text=text)
        return True
    except TelegramError:
        logger.exception("Failed to send message to user_id=%s", user_id)
        return False


async def broadcast(text: str) -> None:
    token = _get_token()
    users = database.get_all_users()
    if not users:
        logger.info("No users found in portfolios.db. Nothing to send.")
        return

    bot = Bot(token=token)
    sent, failed = 0, 0
    for user_id in users:
        if await send_to(bot, user_id, text):
            sent += 1
        else:
            failed += 1
    logger.info("Broadcast complete: %d sent, %d failed.", sent, failed)


async def notify_owner(text: str) -> bool:
    bot = Bot(token=_get_token())
    ok = await send_to(bot, OWNER_USER_ID, text)
    logger.info("Owner DM %s.", "sent" if ok else "failed")
    return ok


def main():
    parser = argparse.ArgumentParser(
        description="Send a plain-text message to stock-bot users. Internal use only."
    )
    parser.add_argument("--message", help="Message text to send.")
    parser.add_argument("--file", help="Path to a text file containing the message.")
    parser.add_argument(
        "--owner", action="store_true",
        help="Send only to the fixed owner ID (see OWNER_USER_ID), instead of broadcasting to every user.",
    )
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

    if args.owner:
        asyncio.run(notify_owner(text))
    else:
        asyncio.run(broadcast(text))


if __name__ == "__main__":
    main()
