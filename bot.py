import logging
import os

from dotenv import load_dotenv
from telegram import BotCommand, MenuButtonCommands
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, MessageHandler, filters

import database
from handlers import route_command, route_menu_callback, route_message
from scheduler import news_alert_job, price_alert_job, summary_dispatcher_job

load_dotenv()

BOT_COMMANDS = [
    BotCommand("start", "Open the guided action menu"),
    BotCommand("menu", "Open guided action buttons"),
    BotCommand("help", "List commands and examples"),
    BotCommand("portfolio", "Show your portfolio"),
    BotCommand("digest", "Send your portfolio summary now"),
    BotCommand("calendar", "Show earnings for your portfolio"),
    BotCommand("alerts", "Show active price alerts"),
    BotCommand("settings", "Show summary and alert settings"),
    BotCommand("pausealerts", "Pause push alerts"),
    BotCommand("resumealerts", "Resume push alerts"),
]

SUPPORTED_COMMANDS = [
    "start",
    "menu",
    "help",
    "peek",
    "add",
    "delete",
    "bought",
    "sold",
    "portfolio",
    "recentnews",
    "digest",
    "earnings",
    "calendar",
    "insight",
    "technicals",
    "alert",
    "alerts",
    "clearalert",
    "settings",
    "settime",
    "settz",
    "pausealerts",
    "resumealerts",
]


async def configure_bot_menu(app: Application):
    await app.bot.set_my_commands(BOT_COMMANDS)
    await app.bot.set_chat_menu_button(menu_button=MenuButtonCommands())


def main():
    logging.basicConfig(
        level=os.environ.get("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not set in your .env file.")

    openai_key = os.environ.get("OPENAI_API_KEY")
    if not openai_key:
        raise RuntimeError("OPENAI_API_KEY is not set in your .env file.")

    hour = int(os.environ.get("MORNING_SUMMARY_HOUR", 6))
    minute = int(os.environ.get("MORNING_SUMMARY_MINUTE", 31))
    database.DEFAULT_SUMMARY_HOUR = hour
    database.DEFAULT_SUMMARY_MINUTE = minute
    database.init_db()

    app = Application.builder().token(token).post_init(configure_bot_menu).build()

    for command in SUPPORTED_COMMANDS:
        app.add_handler(CommandHandler(command, route_command))
    app.add_handler(CallbackQueryHandler(route_menu_callback, pattern=r"^menu:"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, route_message))

    # Existing env vars still seed the default setting for new users. The dispatcher
    # checks every minute so each user can have their own local summary time.
    app.job_queue.run_repeating(summary_dispatcher_job, interval=60, first=10)  # type: ignore
    app.job_queue.run_repeating(news_alert_job, interval=600, first=10)  # type: ignore
    app.job_queue.run_repeating(price_alert_job, interval=300, first=30)  # type: ignore

    logging.getLogger(__name__).info(
        "Bot is running. Default morning summary time is %02d:%02d. News alerts every 10 min.",
        hour,
        minute,
    )
    app.run_polling()


if __name__ == "__main__":
    main()
