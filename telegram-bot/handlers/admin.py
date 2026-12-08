"""
/settings command handler for Deligold bot admins.
Allows toggling the price source, changing channel ID,
products URL, and admin user IDs.
"""

import logging

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    ContextTypes,
    CommandHandler,
    CallbackQueryHandler,
    ConversationHandler,
    MessageHandler,
    filters,
)

from database.db import get_setting, set_setting

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Conversation states for settings editing
# ---------------------------------------------------------------------------
(
    SETTINGS_MENU,
    AWAIT_CHANNEL_ID,
    AWAIT_PRODUCTS_URL,
    AWAIT_ADMIN_IDS,
) = range(4)

# Callback data
CB_SOURCE_DELIGOLD = "settings:source:deligold"
CB_SOURCE_AKBARI = "settings:source:akbari"
CB_CHANGE_CHANNEL = "settings:change:channel"
CB_CHANGE_URL = "settings:change:url"
CB_CHANGE_ADMINS = "settings:change:admins"
CB_SETTINGS_BACK = "settings:back"
CB_SETTINGS_CLOSE = "settings:close"


def _admin_check(update: Update) -> bool:
    from config import ADMIN_IDS
    user_id = update.effective_user.id if update.effective_user else None
    return user_id in ADMIN_IDS


async def _build_settings_text_and_keyboard() -> tuple[str, InlineKeyboardMarkup]:
    source = await get_setting("source") or "deligold"
    channel = await get_setting("channel_id") or "تنظیم نشده"
    url = await get_setting("products_url") or "تنظیم نشده"
    admin_ids = await get_setting("admin_ids") or "تنظیم نشده"

    source_label = "دلیگلد 🟢" if source == "deligold" else "اکباری 🟢"
    other_source_label = "اکباری" if source == "deligold" else "دلیگلد"
    toggle_cb = CB_SOURCE_AKBARI if source == "deligold" else CB_SOURCE_DELIGOLD

    text = (
        "⚙️ <b>تنظیمات ربات دلیگلد</b>\n\n"
        f"🔸 منبع قیمت فعال: <b>{source_label}</b>\n"
        f"🔸 کانال: <code>{channel}</code>\n"
        f"🔸 لینک محصولات: {url}\n"
        f"🔸 ادمین‌ها: <code>{admin_ids}</code>"
    )

    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    f"🔄 تغییر منبع به {other_source_label}", callback_data=toggle_cb
                )
            ],
            [
                InlineKeyboardButton(
                    "📢 تغییر کانال", callback_data=CB_CHANGE_CHANNEL
                )
            ],
            [
                InlineKeyboardButton(
                    "🔗 تغییر لینک محصولات", callback_data=CB_CHANGE_URL
                )
            ],
            [
                InlineKeyboardButton(
                    "👤 تغییر ادمین‌ها", callback_data=CB_CHANGE_ADMINS
                )
            ],
            [InlineKeyboardButton("❌ بستن", callback_data=CB_SETTINGS_CLOSE)],
        ]
    )
    return text, keyboard


# ---------------------------------------------------------------------------
# Entry: /settings
# ---------------------------------------------------------------------------

async def settings_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    if not _admin_check(update):
        await update.message.reply_text("⛔ شما دسترسی ادمین ندارید.")
        return ConversationHandler.END

    text, keyboard = await _build_settings_text_and_keyboard()
    await update.message.reply_text(text, reply_markup=keyboard, parse_mode="HTML")
    return SETTINGS_MENU


# ---------------------------------------------------------------------------
# Settings menu callbacks
# ---------------------------------------------------------------------------

async def settings_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    query = update.callback_query
    await query.answer()
    cb = query.data

    if cb == CB_SOURCE_DELIGOLD:
        await set_setting("source", "deligold")
        text, keyboard = await _build_settings_text_and_keyboard()
        await query.edit_message_text(text, reply_markup=keyboard, parse_mode="HTML")
        return SETTINGS_MENU

    if cb == CB_SOURCE_AKBARI:
        await set_setting("source", "akbari")
        text, keyboard = await _build_settings_text_and_keyboard()
        await query.edit_message_text(text, reply_markup=keyboard, parse_mode="HTML")
        return SETTINGS_MENU

    if cb == CB_CHANGE_CHANNEL:
        await query.edit_message_text(
            "📢 آیدی کانال جدید را وارد کنید (مثال: @mychannel یا -1001234567890):"
        )
        return AWAIT_CHANNEL_ID

    if cb == CB_CHANGE_URL:
        await query.edit_message_text(
            "🔗 لینک جدید صفحه محصولات را وارد کنید:"
        )
        return AWAIT_PRODUCTS_URL

    if cb == CB_CHANGE_ADMINS:
        await query.edit_message_text(
            "👤 آیدی عددی ادمین‌ها را با کاما جدا کنید (مثال: 123456,789012):"
        )
        return AWAIT_ADMIN_IDS

    if cb == CB_SETTINGS_CLOSE:
        await query.edit_message_text("✅ تنظیمات بسته شد.")
        return ConversationHandler.END

    return SETTINGS_MENU


# ---------------------------------------------------------------------------
# Awaiting new values
# ---------------------------------------------------------------------------

async def receive_channel_id(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    new_channel = update.message.text.strip()
    await set_setting("channel_id", new_channel)
    text, keyboard = await _build_settings_text_and_keyboard()
    await update.message.reply_text(
        f"✅ کانال به <code>{new_channel}</code> تغییر یافت.\n\n{text}",
        reply_markup=keyboard,
        parse_mode="HTML",
    )
    return SETTINGS_MENU


async def receive_products_url(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    new_url = update.message.text.strip()
    await set_setting("products_url", new_url)
    text, keyboard = await _build_settings_text_and_keyboard()
    await update.message.reply_text(
        f"✅ لینک محصولات به‌روزرسانی شد.\n\n{text}",
        reply_markup=keyboard,
        parse_mode="HTML",
    )
    return SETTINGS_MENU


async def receive_admin_ids(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    raw = update.message.text.strip()
    # Validate: all parts must be digits
    parts = [p.strip() for p in raw.split(",") if p.strip()]
    if not all(p.isdigit() for p in parts):
        await update.message.reply_text(
            "❌ فرمت نادرست. لطفاً فقط اعداد با کاما وارد کنید:"
        )
        return AWAIT_ADMIN_IDS

    await set_setting("admin_ids", ",".join(parts))
    text, keyboard = await _build_settings_text_and_keyboard()
    await update.message.reply_text(
        f"✅ لیست ادمین‌ها به‌روزرسانی شد.\n\n{text}",
        reply_markup=keyboard,
        parse_mode="HTML",
    )
    return SETTINGS_MENU


async def cancel_settings(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    await update.message.reply_text("❌ ویرایش تنظیمات لغو شد.")
    return ConversationHandler.END


# ---------------------------------------------------------------------------
# Build and return the ConversationHandler
# ---------------------------------------------------------------------------

def build_settings_handler() -> ConversationHandler:
    return ConversationHandler(
        entry_points=[CommandHandler("settings", settings_command)],
        states={
            SETTINGS_MENU: [
                CallbackQueryHandler(
                    settings_callback,
                    pattern=r"^settings:",
                )
            ],
            AWAIT_CHANNEL_ID: [
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND, receive_channel_id
                )
            ],
            AWAIT_PRODUCTS_URL: [
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND, receive_products_url
                )
            ],
            AWAIT_ADMIN_IDS: [
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND, receive_admin_ids
                )
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel_settings)],
        allow_reentry=True,
    )
