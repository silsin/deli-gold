"""
Deligold Telegram Bot — main entry point.

Usage:
    python bot.py
"""

import asyncio
import logging

from telegram import Update, ReplyKeyboardMarkup, KeyboardButton
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, MessageHandler, ContextTypes, filters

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


MAIN_KEYBOARD = ReplyKeyboardMarkup(
    [
        [KeyboardButton("📝 پست جدید"), KeyboardButton("⚙️ تنظیمات")],
    ],
    resize_keyboard=True,
    persistent=True,
)


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    from config import ADMIN_IDS
    if update.effective_user.id not in ADMIN_IDS:
        await update.message.reply_text("⛔ شما دسترسی ادمین ندارید.")
        return
    await update.message.reply_text(
        "سلام! 👋\nاز دکمه‌های زیر استفاده کنید:",
        reply_markup=MAIN_KEYBOARD,
    )


async def keyboard_router(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Route persistent keyboard button taps to the right command."""
    from config import ADMIN_IDS
    if update.effective_user.id not in ADMIN_IDS:
        return
    text = update.message.text
    if text == "📝 پست جدید":
        update.message.text = "/newpost"
        await update.message.reply_text("📝 نام محصول را وارد کنید:")
        # Delegate to the conversation by injecting /newpost
        from handlers.post_creator import newpost_start
        await newpost_start(update, context)
    elif text == "⚙️ تنظیمات":
        from handlers.admin import settings_command
        await settings_command(update, context)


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

    # Keyboard button router — lower priority than conversation handlers
    application.add_handler(
        MessageHandler(
            filters.TEXT & filters.Regex(r"^(📝 پست جدید|⚙️ تنظیمات)$"),
            keyboard_router,
        ),
        group=1,
    )

    logger.info("Deligold bot starting…")
    application.run_polling(allowed_updates=["message", "callback_query"])


if __name__ == "__main__":
    main()
