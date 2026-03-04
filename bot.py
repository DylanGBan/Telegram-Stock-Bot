import datetime
import os

import pytz

from dotenv import load_dotenv
from telegram.ext import Application, MessageHandler, filters

from database import init_db
from handlers import route_message
from scheduler import morning_summary_job, news_alert_job

load_dotenv()


def main():
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not set in your .env file.")

    openai_key = os.environ.get("OPENAI_API_KEY")
    if not openai_key:
        raise RuntimeError("OPENAI_API_KEY is not set in your .env file.")

    init_db()

    app = Application.builder().token(token).build()

    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, route_message))

    hour = int(os.environ.get("MORNING_SUMMARY_HOUR", 6))
    minute = int(os.environ.get("MORNING_SUMMARY_MINUTE", 31))
    app.job_queue.run_daily( # type: ignore
        morning_summary_job,
        time=datetime.time(hour=hour, minute=minute, tzinfo=pytz.timezone("America/Los_Angeles")),
    )
    app.job_queue.run_repeating(news_alert_job, interval=600, first=10)  # type: ignore

    print(f"Bot is running. Morning summary scheduled at {hour:02d}:{minute:02d}. News alerts every 10 min.")
    app.run_polling()


if __name__ == "__main__":
    main()
