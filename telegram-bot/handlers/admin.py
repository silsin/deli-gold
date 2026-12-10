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
    AWAIT_ORDER_ID,
    AWAIT_PHONE1,
    AWAIT_PHONE2,
    AWAIT_ADDRESS,
    AWAIT_SHIPPING,
    AWAIT_INSTAGRAM,
    AWAIT_WEBSITE,
    AWAIT_WEBSITE_URL,
    AWAIT_WEBSITE_API_KEY,
    AWAIT_PUBLIC_URL,
    AWAIT_BALE_TOKEN,
    AWAIT_BALE_CHANNEL,
) = range(16)

# Callback data
CB_SOURCE_DELIGOLD = "settings:source:deligold"
CB_SOURCE_AKBARI = "settings:source:akbari"
CB_CHANGE_CHANNEL = "settings:change:channel"
CB_CHANGE_URL = "settings:change:url"
CB_CHANGE_ADMINS = "settings:change:admins"
CB_CHANGE_ORDER_ID = "settings:change:order_id"
CB_CHANGE_PHONE1 = "settings:change:phone1"
CB_CHANGE_PHONE2 = "settings:change:phone2"
CB_CHANGE_ADDRESS = "settings:change:address"
CB_CHANGE_SHIPPING = "settings:change:shipping"
CB_CHANGE_INSTAGRAM = "settings:change:instagram"
CB_CHANGE_WEBSITE = "settings:change:website"
CB_CHANGE_PUBLIC_URL = "settings:change:public_url"
CB_SETTINGS_BACK = "settings:back"
CB_SETTINGS_CLOSE = "settings:close"
CB_TOGGLE_WEBSITE_POST = "settings:toggle:website_post"
CB_CHANGE_WEBSITE_URL = "settings:change:website_url"
CB_CHANGE_WEBSITE_API_KEY = "settings:change:website_api_key"
CB_TOGGLE_BALE = "settings:toggle:bale"
CB_CHANGE_BALE_TOKEN = "settings:change:bale_token"
CB_CHANGE_BALE_CHANNEL = "settings:change:bale_channel"
CB_TOGGLE_SECTION_PREFIX = "settings:toggle:section:"

SECTION_TOGGLES = [
    ("show_order_id",  "آیدی سفارش"),
    ("show_phone1",    "تلفن ۱"),
    ("show_phone2",    "تلفن ۲"),
    ("show_address",   "آدرس"),
    ("show_shipping",  "متن ارسال"),
    ("show_instagram", "اینستاگرام"),
    ("show_website",   "وبسایت"),
    ("show_size",      "سایز"),
    ("show_profit",    "درصد سود"),
]


def _admin_check(update: Update) -> bool:
    from config import ADMIN_IDS
    user_id = update.effective_user.id if update.effective_user else None
    return user_id in ADMIN_IDS


async def _build_settings_text_and_keyboard() -> tuple[str, InlineKeyboardMarkup]:
    source = await get_setting("source") or "deligold"
    channel = await get_setting("channel_id") or "تنظیم نشده"
    url = await get_setting("products_url") or "تنظیم نشده"
    admin_ids = await get_setting("admin_ids") or "تنظیم نشده"
    order_id = await get_setting("order_id") or "تنظیم نشده"
    phone1 = await get_setting("phone1") or "تنظیم نشده"
    phone2 = await get_setting("phone2") or "تنظیم نشده"
    address = await get_setting("address") or "تنظیم نشده"
    shipping = await get_setting("shipping_note") or "تنظیم نشده"
    instagram = await get_setting("instagram") or "تنظیم نشده"
    website = await get_setting("website") or "تنظیم نشده"
    website_post_enabled = await get_setting("website_post_enabled") or "0"
    website_url = await get_setting("website_url") or "تنظیم نشده"
    website_api_key = await get_setting("website_api_key") or "تنظیم نشده"
    bale_enabled = await get_setting("bale_enabled") or "0"
    bale_token = await get_setting("bale_token") or ""
    bale_channel = await get_setting("bale_channel_id") or "تنظیم نشده"

    source_label = "دلیگلد 🟢" if source == "deligold" else "اکباری 🟢"
    other_source_label = "اکباری" if source == "deligold" else "دلیگلد"
    toggle_cb = CB_SOURCE_AKBARI if source == "deligold" else CB_SOURCE_DELIGOLD

    website_post_label = "فعال ✅" if website_post_enabled == "1" else "غیرفعال ❌"
    website_toggle_label = (
        "🌐 ارسال به سایت: فعال" if website_post_enabled == "1"
        else "🌐 ارسال به سایت: غیرفعال"
    )
    # Mask API key for display
    masked_key = (website_api_key[:4] + "***") if len(website_api_key) > 4 else website_api_key

    text = (
        "⚙️ <b>تنظیمات ربات دلیگلد</b>\n\n"
        f"🔸 منبع قیمت فعال: <b>{source_label}</b>\n"
        f"🔸 کانال: <code>{channel}</code>\n"
        f"🔸 لینک محصولات: {url}\n"
        f"🔸 ادمین‌ها: <code>{admin_ids}</code>\n\n"
        "<b>فوتر پیام:</b>\n"
        f"🔸 سفارش: {order_id}\n"
        f"🔸 تلفن ۱: {phone1}\n"
        f"🔸 تلفن ۲: {phone2}\n"
        f"🔸 آدرس: {address}\n"
        f"🔸 ارسال: {shipping}\n"
        f"🔸 اینستاگرام: {instagram}\n"
        f"🔸 وبسایت: {website}\n\n"
        "<b>ارسال به سایت:</b>\n"
        f"🔸 وضعیت: {website_post_label}\n"
        f"🔸 آدرس سایت: {website_url}\n"
        f"🔸 کلید API: {masked_key}\n\n"
        "<b>بله:</b>\n"
        f"🔸 وضعیت: {'فعال ✅' if bale_enabled == '1' else 'غیرفعال ❌'}\n"
        f"🔸 کانال: {bale_channel}\n"
        f"🔸 توکن: {'تنظیم شده ✅' if bale_token else 'تنظیم نشده ❌'}"
    )

    bale_toggle_label = "🔵 بله: فعال" if bale_enabled == "1" else "🔵 بله: غیرفعال"

    keyboard = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(f"🔄 تغییر منبع به {other_source_label}", callback_data=toggle_cb)],
            [InlineKeyboardButton("📢 تغییر کانال", callback_data=CB_CHANGE_CHANNEL)],
            [InlineKeyboardButton("🔗 تغییر لینک محصولات", callback_data=CB_CHANGE_URL)],
            [InlineKeyboardButton("👤 تغییر ادمین‌ها", callback_data=CB_CHANGE_ADMINS)],
            [InlineKeyboardButton("📦 آیدی سفارش", callback_data=CB_CHANGE_ORDER_ID)],
            [
                InlineKeyboardButton("📞 تلفن ۱", callback_data=CB_CHANGE_PHONE1),
                InlineKeyboardButton("📞 تلفن ۲", callback_data=CB_CHANGE_PHONE2),
            ],
            [InlineKeyboardButton("📍 آدرس", callback_data=CB_CHANGE_ADDRESS)],
            [InlineKeyboardButton("🚚 متن ارسال", callback_data=CB_CHANGE_SHIPPING)],
            [
                InlineKeyboardButton("📸 اینستاگرام", callback_data=CB_CHANGE_INSTAGRAM),
                InlineKeyboardButton("🌐 وبسایت", callback_data=CB_CHANGE_WEBSITE),
            ],
            [InlineKeyboardButton(website_toggle_label, callback_data=CB_TOGGLE_WEBSITE_POST)],
            [InlineKeyboardButton("🔗 آدرس داخلی سایت", callback_data=CB_CHANGE_WEBSITE_URL)],
            [InlineKeyboardButton("🌍 آدرس عمومی سایت", callback_data=CB_CHANGE_PUBLIC_URL)],
            [InlineKeyboardButton("🔑 کلید API سایت", callback_data=CB_CHANGE_WEBSITE_API_KEY)],
            [InlineKeyboardButton(bale_toggle_label, callback_data=CB_TOGGLE_BALE)],
            [InlineKeyboardButton("🔵 توکن بله", callback_data=CB_CHANGE_BALE_TOKEN),
             InlineKeyboardButton("🔵 کانال بله", callback_data=CB_CHANGE_BALE_CHANNEL)],
            [InlineKeyboardButton("👁 نمایش/پنهان بخش‌های پیام", callback_data="settings:sections")],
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

    if cb == CB_CHANGE_ORDER_ID:
        await query.edit_message_text("📦 آیدی سفارش جدید را وارد کنید (مثال: @maarble_co):")
        return AWAIT_ORDER_ID

    if cb == CB_CHANGE_PHONE1:
        await query.edit_message_text("📞 شماره تلفن اول را وارد کنید:")
        return AWAIT_PHONE1

    if cb == CB_CHANGE_PHONE2:
        await query.edit_message_text("📞 شماره تلفن دوم را وارد کنید:")
        return AWAIT_PHONE2

    if cb == CB_CHANGE_ADDRESS:
        await query.edit_message_text("📍 آدرس جدید را وارد کنید:")
        return AWAIT_ADDRESS

    if cb == CB_CHANGE_SHIPPING:
        await query.edit_message_text("🚚 متن توضیح ارسال را وارد کنید:")
        return AWAIT_SHIPPING

    if cb == CB_CHANGE_INSTAGRAM:
        await query.edit_message_text("📸 آدرس اینستاگرام را وارد کنید:")
        return AWAIT_INSTAGRAM

    if cb == CB_CHANGE_WEBSITE:
        await query.edit_message_text("🌐 آدرس وبسایت را وارد کنید:")
        return AWAIT_WEBSITE

    if cb == CB_TOGGLE_WEBSITE_POST:
        current = await get_setting("website_post_enabled") or "0"
        new_val = "0" if current == "1" else "1"
        await set_setting("website_post_enabled", new_val)
        text, keyboard = await _build_settings_text_and_keyboard()
        await query.edit_message_text(text, reply_markup=keyboard, parse_mode="HTML")
        return SETTINGS_MENU

    if cb == CB_CHANGE_WEBSITE_URL:
        await query.edit_message_text(
            "🔗 آدرس کامل سایت را وارد کنید (مثال: https://deligold.ir):"
        )
        return AWAIT_WEBSITE_URL

    if cb == CB_CHANGE_WEBSITE_API_KEY:
        await query.edit_message_text("🔑 کلید API سایت را وارد کنید:")
        return AWAIT_WEBSITE_API_KEY

    if cb == CB_CHANGE_PUBLIC_URL:
        await query.edit_message_text("🌍 آدرس عمومی سایت را وارد کنید (مثال: https://deligold.ir):")
        return AWAIT_PUBLIC_URL

    if cb == CB_TOGGLE_BALE:
        current = await get_setting("bale_enabled") or "0"
        await set_setting("bale_enabled", "0" if current == "1" else "1")
        text, keyboard = await _build_settings_text_and_keyboard()
        await query.edit_message_text(text, reply_markup=keyboard, parse_mode="HTML")
        return SETTINGS_MENU

    if cb == CB_CHANGE_BALE_TOKEN:
        await query.edit_message_text("🔵 توکن بات بله را وارد کنید:")
        return AWAIT_BALE_TOKEN

    if cb == CB_CHANGE_BALE_CHANNEL:
        await query.edit_message_text("🔵 آیدی کانال بله را وارد کنید (مثال: @dellygold):")
        return AWAIT_BALE_CHANNEL

    if cb == CB_SETTINGS_CLOSE:
        await query.edit_message_text("✅ تنظیمات بسته شد.")
        return ConversationHandler.END

    if cb == "settings:sections":
        keyboard = await _build_sections_keyboard()
        await query.edit_message_text(
            "👁 نمایش یا پنهان کردن بخش‌های پیام را انتخاب کنید:",
            reply_markup=keyboard,
        )
        return SETTINGS_MENU

    if cb == "settings:sections_back":
        text, keyboard = await _build_settings_text_and_keyboard()
        await query.edit_message_text(text, reply_markup=keyboard, parse_mode="HTML")
        return SETTINGS_MENU

    if cb.startswith(CB_TOGGLE_SECTION_PREFIX):
        key = cb[len(CB_TOGGLE_SECTION_PREFIX):]
        current = await get_setting(key)
        new_val = "0" if current != "0" else "1"
        await set_setting(key, new_val)
        keyboard = await _build_sections_keyboard()
        await query.edit_message_reply_markup(reply_markup=keyboard)
        return SETTINGS_MENU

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


async def _simple_setting(update, key: str, label: str) -> int:
    value = update.message.text.strip()
    await set_setting(key, value)
    text, keyboard = await _build_settings_text_and_keyboard()
    await update.message.reply_text(
        f"✅ {label} به‌روزرسانی شد.\n\n{text}",
        reply_markup=keyboard,
        parse_mode="HTML",
    )
    return SETTINGS_MENU


async def receive_order_id(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    return await _simple_setting(update, "order_id", "آیدی سفارش")

async def receive_phone1(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    return await _simple_setting(update, "phone1", "تلفن اول")

async def receive_phone2(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    return await _simple_setting(update, "phone2", "تلفن دوم")

async def receive_address(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    return await _simple_setting(update, "address", "آدرس")

async def receive_shipping(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    return await _simple_setting(update, "shipping_note", "متن ارسال")

async def receive_instagram(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    return await _simple_setting(update, "instagram", "اینستاگرام")

async def receive_website(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    return await _simple_setting(update, "website", "وبسایت")


async def receive_website_url(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    return await _simple_setting(update, "website_url", "آدرس سایت")


async def receive_website_api_key(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    return await _simple_setting(update, "website_api_key", "کلید API سایت")

async def receive_public_url(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    return await _simple_setting(update, "website_public_url", "آدرس عمومی سایت")

async def receive_bale_token(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    return await _simple_setting(update, "bale_token", "توکن بله")

async def receive_bale_channel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    return await _simple_setting(update, "bale_channel_id", "کانال بله")


async def _build_sections_keyboard() -> InlineKeyboardMarkup:
    buttons = []
    for key, label in SECTION_TOGGLES:
        val = await get_setting(key)
        icon = "✅" if val != "0" else "❌"
        buttons.append([InlineKeyboardButton(
            f"{icon} {label}",
            callback_data=f"{CB_TOGGLE_SECTION_PREFIX}{key}"
        )])
    buttons.append([InlineKeyboardButton("🔙 بازگشت", callback_data="settings:sections_back")])
    return InlineKeyboardMarkup(buttons)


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
        entry_points=[
            CommandHandler("settings", settings_command),
            MessageHandler(filters.TEXT & filters.Regex(r"^⚙️ تنظیمات$"), settings_command),
        ],
        states={
            SETTINGS_MENU: [
                CallbackQueryHandler(settings_callback, pattern=r"^settings:")
            ],
            AWAIT_CHANNEL_ID: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_channel_id)
            ],
            AWAIT_PRODUCTS_URL: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_products_url)
            ],
            AWAIT_ADMIN_IDS: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_admin_ids)
            ],
            AWAIT_ORDER_ID: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_order_id)
            ],
            AWAIT_PHONE1: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_phone1)
            ],
            AWAIT_PHONE2: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_phone2)
            ],
            AWAIT_ADDRESS: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_address)
            ],
            AWAIT_SHIPPING: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_shipping)
            ],
            AWAIT_INSTAGRAM: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_instagram)
            ],
            AWAIT_WEBSITE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_website)
            ],
            AWAIT_WEBSITE_URL: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_website_url)
            ],
            AWAIT_WEBSITE_API_KEY: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_website_api_key)
            ],
            AWAIT_PUBLIC_URL: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_public_url)
            ],
            AWAIT_BALE_TOKEN: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_bale_token)
            ],
            AWAIT_BALE_CHANNEL: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_bale_channel)
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel_settings)],
        allow_reentry=True,
    )
