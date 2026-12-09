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
        [KeyboardButton("💰 قیمت لحظه‌ای")],
    ],
    resize_keyboard=True,
)


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    from config import ADMIN_IDS
    user_id = update.effective_user.id

    # Handle deep-link price query: /start price_<post_id>
    if context.args and context.args[0].startswith("price_"):
        try:
            post_id = int(context.args[0][6:])
            await _send_price_message(update, context, post_id)
            return
        except (ValueError, IndexError):
            pass

    if user_id not in ADMIN_IDS:
        await update.message.reply_text("سلام! برای استعلام قیمت روی دکمه محصول کلیک کنید.")
        return
    await update.message.reply_text(
        "سلام! 👋\nاز دکمه‌های زیر استفاده کنید:",
        reply_markup=MAIN_KEYBOARD,
    )


async def _send_price_message(update: Update, context, post_id: int) -> None:
    from handlers.post_creator import get_pending_post_public
    from handlers.price_fetcher import get_active_price
    from templates.message_template import format_price

    post = await get_pending_post_public(post_id)
    if not post:
        await update.message.reply_text("اطلاعات محصول یافت نشد.")
        return

    try:
        price_per_gram = await get_active_price()
    except ValueError as exc:
        await update.message.reply_text(f"⚠️ {exc}")
        return

    weight = post["weight"]
    fee = post["fee"]
    final_price = int(weight * price_per_gram * (1 + fee / 100))

    await update.message.reply_text(
        f"💰 استعلام قیمت لحظه‌ای\n\n"
        f"✨ {post['product_name']}\n"
        f"🔸 وزن: {weight} گرم\n"
        f"🔸 اجرت: {fee}٪\n"
        f"🔸 فی لحظه‌ای: {format_price(price_per_gram)} تومان\n"
        f"🔅 قیمت نهایی: {format_price(final_price)} تومان\n"
        f"🔑 کد محصول: {post['product_code']}"
    )


async def prices_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    from config import ADMIN_IDS
    if update.effective_user.id not in ADMIN_IDS:
        return

    await update.message.reply_text("در حال دریافت قیمت‌ها...")

    import aiohttp
    from templates.message_template import format_price

    async def fetch(url: str) -> dict | None:
        try:
            async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(ssl=False)) as s:
                async with s.get(url, timeout=aiohttp.ClientTimeout(total=10)) as r:
                    if r.status == 200:
                        d = await r.json()
                        return d.get("data") if d.get("success") else None
        except Exception:
            return None

    # Fetch from delly-gold (akbari/estjt) and delly-api (fallback board)
    dg = await fetch("http://localhost:4200/api/admin/gold-price")
    board = await fetch("http://localhost:7456/market/board")

    lines = ["📊 <b>قیمت‌های لحظه‌ای</b>\n"]

    if dg:
        source = dg.get("sourceTitle") or dg.get("source") or "دلی گلد"
        rates = dg.get("rates", {})
        changes = dg.get("changes", {})

        def ch(key: str) -> str:
            c = changes.get(key, {})
            if not c:
                return ""
            arrow = "🔺" if c.get("isUp") else "🔻"
            pct = c.get("percent", 0)
            return f" {arrow} {pct}٪"

        lines.append(f"🏪 <b>{source}</b>")
        if rates.get("gold18k"):
            lines.append(f"🔸 طلای ۱۸ عیار: {format_price(rates['gold18k'])} تومان{ch('gold18k')}")
        if rates.get("gold24k"):
            lines.append(f"🔸 طلای ۲۴ عیار: {format_price(rates['gold24k'])} تومان{ch('gold24k')}")
        if rates.get("mazanehTehran"):
            lines.append(f"🔸 مظنه: {format_price(rates['mazanehTehran'])} تومان{ch('mazanehTehran')}")
        if rates.get("coinNew"):
            lines.append(f"🔸 سکه امامی: {format_price(rates['coinNew'])} تومان{ch('coinNew')}")
        if rates.get("coinOld"):
            lines.append(f"🔸 سکه قدیم: {format_price(rates['coinOld'])} تومان{ch('coinOld')}")
        if rates.get("coinHalf"):
            lines.append(f"🔸 نیم سکه: {format_price(rates['coinHalf'])} تومان{ch('coinHalf')}")
        if rates.get("coinQuarter"):
            lines.append(f"🔸 ربع سکه: {format_price(rates['coinQuarter'])} تومان{ch('coinQuarter')}")
        if dg.get("ounceDollar"):
            lines.append(f"🔸 اونس: ${format_price(dg['ounceDollar'])}")
        lines.append("")

    if board:
        quotes = board.get("quotes", {})
        source = board.get("source", "delly-api")
        stale = board.get("stale", False)
        stale_note = " ⚠️ (fallback)" if stale else ""
        lines.append(f"🏦 <b>delly-api{stale_note}</b>")
        if quotes.get("GOLD18"):
            lines.append(f"🔸 طلای ۱۸ عیار: {format_price(quotes['GOLD18']['price'])} تومان")
        if quotes.get("COIN_NEW"):
            lines.append(f"🔸 سکه امامی: {format_price(quotes['COIN_NEW']['price'])} تومان")

    if not dg and not board:
        lines.append("⚠️ هیچ منبع قیمتی در دسترس نیست.")

    await update.message.reply_text("\n".join(lines), parse_mode="HTML")


async def test_alert(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup
    keyboard = InlineKeyboardMarkup([[
        InlineKeyboardButton("تست پاپ‌آپ", callback_data="test_alert")
    ]])
    await update.message.reply_text("روی دکمه کلیک کن:", reply_markup=keyboard)


async def test_alert_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer("این یک پاپ‌آپ تست است! ✅", show_alert=True)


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

    # Price query callback — group -1 runs first
    application.add_handler(
        CallbackQueryHandler(
            price_query_callback,
            pattern=f"^{CB_PRICE_QUERY_PREFIX}",
            block=True,
        ),
        group=-1,
    )

    # Price keyboard button — group -1 so it runs before conversation handlers
    application.add_handler(
        MessageHandler(
            filters.TEXT & filters.Regex(r"^💰 قیمت لحظه‌ای$"),
            prices_command,
        ),
        group=-1,
    )

    # Conversation handlers
    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("prices", prices_command))
    application.add_handler(CommandHandler("testalert", test_alert))
    application.add_handler(CallbackQueryHandler(test_alert_callback, pattern="^test_alert$"))
    application.add_handler(build_post_creator_handler())
    application.add_handler(build_settings_handler())

    logger.info("Deligold bot starting…")
    application.run_polling(allowed_updates=["message", "callback_query", "channel_post"])


if __name__ == "__main__":
    main()
