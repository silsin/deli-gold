"""
Deligold Telegram Bot — main entry point.

Usage:
    python bot.py
"""

import asyncio
import logging

from telegram import Update
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes

import config
from database.db import init_db
from handlers.admin import build_settings_handler
from handlers.post_creator import (
    build_post_creator_handler,
    price_query_callback,
    CB_PRICE_QUERY_PREFIX,
)

logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


async def post_init(application: Application) -> None:
    """Initialise the database before the bot starts polling."""
    await init_db()
    logger.info("Database initialised.")


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "سلام! 👋\n\n"
        "برای ایجاد پست جدید دستور /newpost را ارسال کنید.\n"
        "برای تنظیمات دستور /settings را ارسال کنید."
    )


def main() -> None:
    if not config.BOT_TOKEN:
        raise RuntimeError(
            "BOT_TOKEN is not set. Copy .env.example to .env and fill in your token."
        )

    application = (
        Application.builder()
        .token(config.BOT_TOKEN)
        .post_init(post_init)
        .build()
    )

    # Conversation handlers (must be registered before standalone CallbackQueryHandlers)
    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(build_post_creator_handler())
    application.add_handler(build_settings_handler())

    # Standalone callback: price query from published channel posts
    application.add_handler(
        CallbackQueryHandler(
            price_query_callback,
            pattern=f"^{CB_PRICE_QUERY_PREFIX}",
        )
    )

    logger.info("Deligold bot starting…")
    application.run_polling(allowed_updates=["message", "callback_query"])


if __name__ == "__main__":
    main()
