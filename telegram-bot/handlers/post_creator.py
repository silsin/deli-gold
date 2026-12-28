"""
ConversationHandler for step-by-step post creation.

States:
  ASK_NAME → ASK_WEIGHT → ASK_SIZE → ASK_FEE → ASK_CODE → ASK_MEDIA
  → PREVIEW → (EDIT_FIELD → EDIT_VALUE → PREVIEW) | CONFIRM | CANCEL
  → SELECT_CATEGORY  (optional, only when website_post_enabled == "1")
"""

import logging
import re
import unicodedata

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Update,
    InputMediaPhoto,
    InputMediaVideo,
)
from telegram.constants import KeyboardButtonStyle
from telegram.ext import (
    ContextTypes,
    ConversationHandler,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    filters,
)

from database.db import get_setting, save_pending_post, get_pending_post
from handlers.price_fetcher import get_active_price
from templates.message_template import format_post

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Conversation states
# ---------------------------------------------------------------------------
(
    ASK_NAME,
    ASK_WEIGHT,
    ASK_SIZE,
    ASK_FEE,
    ASK_PROFIT,
    ASK_CODE,
    ASK_MEDIA,
    PREVIEW,
    EDIT_FIELD,
    EDIT_VALUE,
    SELECT_CATEGORY,
) = range(11)

# Field metadata used for the edit menu
FIELDS = [
    ("product_name", "نام محصول"),
    ("weight", "وزن"),
    ("size", "سایز"),
    ("fee", "اجرت (درصد)"),
    ("profit", "درصد سود"),
    ("product_code", "کد محصول"),
    ("media", "عکس / ویدیو"),
]

FIELD_KEYS = [f[0] for f in FIELDS]
FIELD_LABELS = {f[0]: f[1] for f in FIELDS}

# Callback data prefixes
CB_CONFIRM = "post:confirm"
CB_CONFIRM_BOTH = "post:confirm:both"
CB_CONFIRM_ALL = "post:confirm:all"
CB_CONFIRM_CHANNEL = "post:confirm:channel"
CB_CONFIRM_BALE = "post:confirm:bale"
CB_CONFIRM_WEBSITE = "post:confirm:website"
CB_EDIT = "post:edit"
CB_CANCEL = "post:cancel"
CB_EDIT_FIELD_PREFIX = "post:editfield:"
CB_PRICE_QUERY_PREFIX = "pq:"        # used on published posts
CB_PRODUCTS_BTN = "products_link"    # handled in bot.py
CB_CATEGORY_PREFIX = "post:cat:"     # category selection after channel send
CB_SKIP_CATEGORY = "skip_category"
CB_CAT_NAV_PREFIX = "post:catnav:"   # navigate into a parent's children


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _admin_check(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """Return True if the sender is an authorised admin."""
    from config import ADMIN_IDS
    user_id = update.effective_user.id if update.effective_user else None
    return user_id in ADMIN_IDS


async def _send_preview(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Format and send the preview message with confirm/edit/cancel buttons."""
    data = context.user_data

    try:
        price_per_gram = await get_active_price()
        data["price_per_gram"] = price_per_gram
    except ValueError as exc:
        # Still show preview with last known price or 0
        price_per_gram = data.get("price_per_gram", 0)
        await update.effective_message.reply_text(
            f"⚠️ خطا در دریافت قیمت لحظه‌ای:\n{exc}\n\n"
            "پیش‌نمایش با آخرین قیمت موجود نمایش داده می‌شود."
        )

    text = await format_post(
        product_name=data["product_name"],
        weight=float(data["weight"]),
        size=data["size"],
        fee=float(data["fee"]),
        profit=float(data.get("profit", 0)),
        price_per_gram=price_per_gram,
        product_code=data["product_code"],
    )

    keyboard = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("📤 ارسال به همه", callback_data=CB_CONFIRM_ALL)],
            [InlineKeyboardButton("📢 تلگرام", callback_data=CB_CONFIRM_CHANNEL),
             InlineKeyboardButton("🔵 بله", callback_data=CB_CONFIRM_BALE),
             InlineKeyboardButton("🌐 سایت", callback_data=CB_CONFIRM_WEBSITE)],
            [InlineKeyboardButton("✏️ ویرایش", callback_data=CB_EDIT),
             InlineKeyboardButton("❌ لغو", callback_data=CB_CANCEL)],
            [InlineKeyboardButton("استعلام قیمت لحظه‌ای", callback_data="preview_price", style=KeyboardButtonStyle.PRIMARY)],
            [InlineKeyboardButton("محصولات دیگر", url=await get_setting("products_url") or "https://maarble.ir", style=KeyboardButtonStyle.SUCCESS)],
        ]
    )

    media_type = data.get("media_type")
    file_id = data.get("media_file_id")

    # Send media first (no buttons), then text with buttons
    # This way show_alert popups work (they don't work on photo/video captions)
    if media_type == "photo" and file_id:
        await update.effective_message.reply_photo(photo=file_id)
    elif media_type == "video" and file_id:
        await update.effective_message.reply_video(video=file_id)

    await update.effective_message.reply_text(
        f"📋 پیش‌نمایش پست:\n\n{text}", reply_markup=keyboard
    )
    return PREVIEW


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

async def newpost_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not _admin_check(update, context):
        await update.message.reply_text("⛔ شما دسترسی ادمین ندارید.")
        return ConversationHandler.END

    context.user_data.clear()
    await update.message.reply_text("📝 نام محصول را وارد کنید:")
    return ASK_NAME


# ---------------------------------------------------------------------------
# Step handlers
# ---------------------------------------------------------------------------

async def ask_weight(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data["product_name"] = update.message.text.strip()
    await update.message.reply_text("⚖️ وزن محصول را به گرم وارد کنید:")
    return ASK_WEIGHT


async def ask_size(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    weight_text = update.message.text.strip().replace(",", ".")
    try:
        float(weight_text)
    except ValueError:
        await update.message.reply_text("❌ وزن باید یک عدد باشد. مجدداً وارد کنید:")
        return ASK_WEIGHT
    context.user_data["weight"] = weight_text
    await update.message.reply_text("📏 سایز محصول را وارد کنید:")
    return ASK_SIZE


async def ask_fee(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data["size"] = update.message.text.strip()
    await update.message.reply_text("💰 درصد اجرت را وارد کنید (مثال: ۷.۵):")
    return ASK_FEE


async def ask_code(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    fee_text = update.message.text.strip().replace(",", ".")
    fee_text = fee_text.replace("٫", ".").replace("،", "")
    try:
        float(fee_text)
    except ValueError:
        await update.message.reply_text("❌ اجرت باید یک عدد باشد. مجدداً وارد کنید:")
        return ASK_FEE
    context.user_data["fee"] = fee_text
    await update.message.reply_text("📈 درصد سود را وارد کنید (مثال: ۳):")
    return ASK_PROFIT


async def ask_code_after_profit(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    profit_text = update.message.text.strip().replace(",", ".").replace("٫", ".")
    try:
        float(profit_text)
    except ValueError:
        await update.message.reply_text("❌ درصد سود باید یک عدد باشد. مجدداً وارد کنید:")
        return ASK_PROFIT
    context.user_data["profit"] = profit_text
    await update.message.reply_text("🔑 کد محصول را وارد کنید:")
    return ASK_CODE


async def ask_media(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data["product_code"] = update.message.text.strip()
    await update.message.reply_text("🖼 عکس یا ویدیو محصول را ارسال کنید:")
    return ASK_MEDIA

async def receive_media(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    msg = update.message
    if msg.photo:
        # Largest available photo
        context.user_data["media_type"] = "photo"
        context.user_data["media_file_id"] = msg.photo[-1].file_id
    elif msg.video:
        context.user_data["media_type"] = "video"
        context.user_data["media_file_id"] = msg.video.file_id
    else:
        await msg.reply_text("❌ لطفاً یک عکس یا ویدیو ارسال کنید:")
        return ASK_MEDIA

    return await _send_preview(update, context)


# ---------------------------------------------------------------------------
# Preview callbacks
# ---------------------------------------------------------------------------

async def preview_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    data_str = query.data

    if data_str == CB_CONFIRM:
        await query.answer()
        context.user_data["send_channel"] = True
        context.user_data["send_bale"] = True
        context.user_data["send_website"] = True
        return await _confirm_and_publish(update, context)

    if data_str == CB_CONFIRM_ALL:
        await query.answer()
        context.user_data["send_channel"] = True
        context.user_data["send_bale"] = True
        context.user_data["send_website"] = True
        return await _confirm_and_publish(update, context)

    if data_str == CB_CONFIRM_BOTH:
        await query.answer()
        context.user_data["send_channel"] = True
        context.user_data["send_bale"] = False
        context.user_data["send_website"] = True
        return await _confirm_and_publish(update, context)

    if data_str == CB_CONFIRM_CHANNEL:
        await query.answer()
        context.user_data["send_channel"] = True
        context.user_data["send_bale"] = False
        context.user_data["send_website"] = False
        return await _confirm_and_publish(update, context)

    if data_str == CB_CONFIRM_BALE:
        await query.answer()
        context.user_data["send_channel"] = False
        context.user_data["send_bale"] = True
        context.user_data["send_website"] = False
        return await _confirm_and_publish(update, context)

    if data_str == CB_CONFIRM_WEBSITE:
        await query.answer()
        context.user_data["send_channel"] = False
        context.user_data["send_bale"] = False
        context.user_data["send_website"] = True
        return await _confirm_and_publish(update, context)

    if data_str == CB_EDIT:
        await query.answer()
        return await _show_edit_menu(update, context)

    if data_str == CB_CANCEL:
        return await _cancel(update, context)

    if data_str == "preview_price":
        data = context.user_data
        try:
            price_per_gram = await get_active_price()
        except ValueError as exc:
            await query.answer(str(exc), show_alert=True)
            return PREVIEW
        from templates.message_template import format_price
        profit = float(data.get("profit", 0))
        final_price = int(float(data["weight"]) * price_per_gram * (1 + float(data["fee"]) / 100) * (1 + profit / 100))
        await query.answer(
            f"✨ {data['product_name']}\n"
            f"وزن: {data['weight']} گرم\n"
            f"فی: {format_price(price_per_gram)} تومان\n"
            f"قیمت نهایی: {format_price(final_price)} تومان",
            show_alert=True,
        )
        return PREVIEW

    await query.answer()
    return PREVIEW


async def _confirm_and_publish(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    query = update.callback_query
    data = context.user_data

    channel_id = await get_setting("channel_id")
    if not channel_id:
        from config import CHANNEL_ID
        channel_id = CHANNEL_ID

    products_url = await get_setting("products_url") or "https://maarble.ir"

    # Store product data in the database and embed only the row ID in
    # callback_data to stay well under Telegram's 64-byte limit.
    post_id = await save_pending_post(
        weight=float(data["weight"]),
        fee=float(data["fee"]),
        profit=float(data.get("profit", 0)),
        product_name=data["product_name"],
        product_code=data["product_code"],
    )
    cb_pq = CB_PRICE_QUERY_PREFIX + str(post_id)

    post_keyboard = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("استعلام قیمت لحظه‌ای", callback_data=cb_pq, style=KeyboardButtonStyle.PRIMARY)],
            [InlineKeyboardButton("محصولات دیگر", url=products_url, style=KeyboardButtonStyle.SUCCESS)],
        ]
    )

    text = await format_post(
        product_name=data["product_name"],
        weight=float(data["weight"]),
        size=data["size"],
        fee=float(data["fee"]),
        profit=float(data.get("profit", 0)),
        price_per_gram=data.get("price_per_gram", 0),
        product_code=data["product_code"],
    )

    bot = query.get_bot()
    media_type = data.get("media_type")
    file_id = data.get("media_file_id")

    channel_ok = False
    send_channel = data.get("send_channel", True)
    send_bale = data.get("send_bale", False)
    send_website = data.get("send_website", False)

    if send_channel:
        try:
            if media_type == "photo":
                await bot.send_photo(chat_id=channel_id, photo=file_id, caption=text, reply_markup=post_keyboard)
            elif media_type == "video":
                await bot.send_video(chat_id=channel_id, video=file_id, caption=text, reply_markup=post_keyboard)
            else:
                await bot.send_message(chat_id=channel_id, text=text, reply_markup=post_keyboard)
            channel_ok = True
            await query.message.reply_text("✅ پست با موفقیت در کانال تلگرام منتشر شد!")
        except Exception as exc:
            logger.exception("Failed to publish to Telegram")
            await query.message.reply_text(f"❌ خطا در ارسال به تلگرام:\n{exc}")

    if send_bale:
        bale_token = await get_setting("bale_token") or ""
        bale_channel = await get_setting("bale_channel_id") or ""
        if not bale_token or not bale_channel:
            await query.message.reply_text("⚠️ توکن یا کانال بله تنظیم نشده است.")
        else:
            try:
                from handlers.bale_publisher import send_photo as bale_photo, send_video as bale_video, send_message as bale_msg
                bale_keyboard = {
                    "inline_keyboard": [
                        [{"text": "محصولات دیگر", "url": products_url}],
                    ]
                }
                # Download from Telegram first, then upload to Bale
                if media_type in ("photo", "video") and file_id:
                    tg_file = await bot.get_file(file_id)
                    file_bytes = bytes(await tg_file.download_as_bytearray())
                    path = tg_file.file_path or ""
                    ext = path.rsplit(".", 1)[-1].lower() if "." in path else ("mp4" if media_type == "video" else "jpg")
                    filename = f"media.{ext}"
                    if media_type == "photo":
                        await bale_photo(bale_token, bale_channel, file_bytes, filename, text, bale_keyboard)
                    else:
                        await bale_video(bale_token, bale_channel, file_bytes, filename, text, bale_keyboard)
                else:
                    await bale_msg(bale_token, bale_channel, text, bale_keyboard)
                await query.message.reply_text("✅ پست با موفقیت در کانال بله منتشر شد!")
            except Exception as exc:
                logger.exception("Failed to publish to Bale")
                await query.message.reply_text(f"❌ خطا در ارسال به بله:\n{exc}")

    # ── Optional website posting ──────────────────────────────────────────
    if send_website:
        return await _ask_category(update, context)

    context.user_data.clear()
    return ConversationHandler.END


async def _ask_category(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Fetch categories from the website and present an inline keyboard (top-level only)."""
    website_url = await get_setting("website_url") or ""
    api_key = await get_setting("website_api_key") or ""

    if not website_url:
        await update.callback_query.message.reply_text(
            "⚠️ آدرس سایت تنظیم نشده — ارسال به سایت انجام نشد."
        )
        context.user_data.clear()
        return ConversationHandler.END

    from handlers.website_publisher import fetch_categories
    try:
        cats = await fetch_categories(website_url, api_key)
    except Exception as exc:
        logger.error("Failed to fetch categories: %s", exc)
        await update.callback_query.message.reply_text(
            f"⚠️ خطا در دریافت دسته‌بندی‌ها از سایت: {exc}\nارسال به سایت انجام نشد."
        )
        context.user_data.clear()
        return ConversationHandler.END

    if not cats:
        await update.callback_query.message.reply_text(
            "⚠️ هیچ دسته‌بندی در سایت یافت نشد. ارسال به سایت انجام نشد."
        )
        context.user_data.clear()
        return ConversationHandler.END

    # Store the full flat list for use in navigation
    context.user_data["all_categories"] = cats

    # Filter to top-level items (parent_id is None, "", or absent)
    top_level = [
        cat for cat in cats
        if not cat.get("parent_id")
    ]

    # Build keyboard: parent categories get a nav button, leaves get direct selection
    buttons = []
    for cat in top_level:
        child_count = cat.get("child_count", 0) or 0
        if child_count > 0:
            cb = CB_CAT_NAV_PREFIX + str(cat["id"])
        else:
            cb = CB_CATEGORY_PREFIX + str(cat["id"])
        buttons.append([InlineKeyboardButton(cat["name"], callback_data=cb)])
    buttons.append([InlineKeyboardButton("⏭ رد کردن", callback_data=CB_SKIP_CATEGORY)])

    await update.callback_query.message.reply_text(
        "🌐 دسته‌بندی محصول در سایت را انتخاب کنید:",
        reply_markup=InlineKeyboardMarkup(buttons),
    )
    return SELECT_CATEGORY


async def cat_nav_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Handle navigation into a parent category's children."""
    query = update.callback_query
    await query.answer()

    parent_id = query.data[len(CB_CAT_NAV_PREFIX):]

    if parent_id == "back":
        # Re-show top-level categories
        all_cats = context.user_data.get("all_categories", [])
        top_level = [cat for cat in all_cats if not cat.get("parent_id")]
        buttons = []
        for cat in top_level:
            child_count = cat.get("child_count", 0) or 0
            if child_count > 0:
                cb = CB_CAT_NAV_PREFIX + str(cat["id"])
            else:
                cb = CB_CATEGORY_PREFIX + str(cat["id"])
            buttons.append([InlineKeyboardButton(cat["name"], callback_data=cb)])
        buttons.append([InlineKeyboardButton("⏭ رد کردن", callback_data=CB_SKIP_CATEGORY)])
        await query.edit_message_text(
            "🌐 دسته‌بندی محصول در سایت را انتخاب کنید:",
            reply_markup=InlineKeyboardMarkup(buttons),
        )
        return SELECT_CATEGORY

    # Show children of the selected parent
    all_cats = context.user_data.get("all_categories", [])
    children = [cat for cat in all_cats if str(cat.get("parent_id", "")) == str(parent_id)]

    buttons = []
    for cat in children:
        cb = CB_CATEGORY_PREFIX + str(cat["id"])
        buttons.append([InlineKeyboardButton(cat["name"], callback_data=cb)])
    buttons.append([InlineKeyboardButton("🔙 بازگشت", callback_data=CB_CAT_NAV_PREFIX + "back")])
    buttons.append([InlineKeyboardButton("⏭ رد کردن", callback_data=CB_SKIP_CATEGORY)])

    await query.edit_message_text(
        "🌐 زیر دسته‌بندی را انتخاب کنید:",
        reply_markup=InlineKeyboardMarkup(buttons),
    )
    return SELECT_CATEGORY


async def category_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Handle category selection (or skip) and post the product to the website."""
    query = update.callback_query
    await query.answer()

    data = context.user_data
    cb = query.data

    website_url = await get_setting("website_url") or ""
    api_key = await get_setting("website_api_key") or ""

    if cb == CB_SKIP_CATEGORY:
        category_id = ""
    elif cb.startswith(CB_CATEGORY_PREFIX):
        category_id = cb[len(CB_CATEGORY_PREFIX):]
    else:
        context.user_data.clear()
        return ConversationHandler.END

    await _post_to_website(update, context, category_id, website_url, api_key)
    context.user_data.clear()
    return ConversationHandler.END


async def _post_to_website(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    category_id: str,
    website_url: str,
    api_key: str,
) -> None:
    """Download media, upload to website, create product. Errors are non-fatal."""
    from handlers.website_publisher import upload_media, create_product

    data = context.user_data
    query = update.callback_query

    try:
        # 1. Download media from Telegram
        file_id = data.get("media_file_id")
        media_type = data.get("media_type", "photo")
        uploaded_url: str = ""

        if file_id:
            tg_file = await context.bot.get_file(file_id)
            file_bytes = bytes(await tg_file.download_as_bytearray())
            ext = "mp4" if media_type == "video" else "jpg"
            filename = f"product_{data.get('product_code', 'item')}.{ext}"
            uploaded_url = await upload_media(website_url, api_key, file_bytes, filename)

        # 2. Build slug from product name + code
        slug = _build_slug(data.get("product_name", "product"), data.get("product_code", ""))

        # 3. Calculate price
        price_per_gram = data.get("price_per_gram", 0)
        weight = float(data.get("weight", 0))
        fee = float(data.get("fee", 0))
        base_price = weight * price_per_gram  # fee applied at render time via ajrat_percent

        # 4. Build specs
        specs = []
        if data.get("size"):
            specs.append({"label": "سایز", "value": str(data["size"])})
        if data.get("product_code"):
            specs.append({"label": "کد محصول", "value": str(data["product_code"])})

        # 5. Build payload
        payload: dict = {
            "name": data.get("product_name", ""),
            "slug": slug,
            "weight": weight,
            "karat": 18,
            "ajrat_percent": fee,
            "price": base_price,
            "category_id": category_id,
            "images": [uploaded_url] if uploaded_url and media_type == "photo" else [],
            "videos": [uploaded_url] if uploaded_url and media_type == "video" else [],
            "specs": specs,
            "published": 1,
        }

        # 6. Create product on website
        result = await create_product(website_url, api_key, payload)
        product_slug = result.get("slug", "")
        public_url = await get_setting("website_public_url") or website_url
        # Store slug so channel post price button can link to product page
        context.user_data["website_slug"] = product_slug
        await query.message.reply_text(
            f"✅ محصول در سایت ثبت شد: {public_url.rstrip('/')}/products/{product_slug}"
        )

    except Exception as exc:
        logger.error("Website post failed: %s", exc)
        await query.message.reply_text(
            f"⚠️ خطا در ارسال به سایت: {exc}"
        )


def _build_slug(name: str, code: str) -> str:
    """Build a URL-safe slug. Uses product code as base since names are Persian."""
    import time
    ts = str(int(time.time()))[-6:]  # last 6 digits of timestamp for uniqueness
    if code:
        clean_code = re.sub(r"[^\w]", "", code)
        if clean_code:
            return f"product-{clean_code}-{ts}".lower()
    return f"product-{ts}"


async def _show_edit_menu(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    query = update.callback_query
    buttons = [
        [
            InlineKeyboardButton(
                f"{i + 1}. {FIELD_LABELS[key]}",
                callback_data=f"{CB_EDIT_FIELD_PREFIX}{key}",
            )
        ]
        for i, key in enumerate(FIELD_KEYS)
    ]
    await query.edit_message_text(
        "✏️ کدام فیلد را می‌خواهید ویرایش کنید؟",
        reply_markup=InlineKeyboardMarkup(buttons),
    )
    await query.answer()
    return EDIT_FIELD


async def edit_field_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    query = update.callback_query
    await query.answer()

    field_key = query.data.replace(CB_EDIT_FIELD_PREFIX, "")
    context.user_data["editing_field"] = field_key
    label = FIELD_LABELS.get(field_key, field_key)

    if field_key == "media":
        await query.edit_message_text(f"🖼 لطفاً {label} جدید را ارسال کنید:")
        return EDIT_VALUE

    await query.edit_message_text(f"✏️ مقدار جدید برای «{label}» را وارد کنید:")
    return EDIT_VALUE


async def edit_value_text(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    field = context.user_data.get("editing_field")
    if not field or field == "media":
        return EDIT_VALUE

    new_value = update.message.text.strip()

    # Validate numeric fields
    if field == "weight":
        new_value = new_value.replace(",", ".")
        try:
            float(new_value)
        except ValueError:
            await update.message.reply_text("❌ وزن باید عدد باشد. مجدداً وارد کنید:")
            return EDIT_VALUE

    if field == "fee":
        new_value = new_value.replace(",", ".").replace("٫", ".")
        try:
            float(new_value)
        except ValueError:
            await update.message.reply_text("❌ اجرت باید عدد باشد. مجدداً وارد کنید:")
            return EDIT_VALUE

    if field == "profit":
        new_value = new_value.replace(",", ".").replace("٫", ".")
        try:
            float(new_value)
        except ValueError:
            await update.message.reply_text("❌ درصد سود باید عدد باشد. مجدداً وارد کنید:")
            return EDIT_VALUE

    context.user_data[field] = new_value
    context.user_data.pop("editing_field", None)
    return await _send_preview(update, context)


async def edit_value_media(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    field = context.user_data.get("editing_field")
    if field != "media":
        return EDIT_VALUE

    msg = update.message
    if msg.photo:
        context.user_data["media_type"] = "photo"
        context.user_data["media_file_id"] = msg.photo[-1].file_id
    elif msg.video:
        context.user_data["media_type"] = "video"
        context.user_data["media_file_id"] = msg.video.file_id
    else:
        await msg.reply_text("❌ لطفاً یک عکس یا ویدیو ارسال کنید:")
        return EDIT_VALUE

    context.user_data.pop("editing_field", None)
    return await _send_preview(update, context)


async def _cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    context.user_data.clear()
    await query.edit_message_text("❌ ایجاد پست لغو شد.")
    await query.answer()
    return ConversationHandler.END


async def cancel_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    from bot import MAIN_KEYBOARD
    context.user_data.clear()
    await update.message.reply_text("❌ عملیات لغو شد.", reply_markup=MAIN_KEYBOARD)
    return ConversationHandler.END


# ---------------------------------------------------------------------------
# Price-query callback (triggered from published channel posts)
# ---------------------------------------------------------------------------

async def price_query_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query

    id_str = query.data[len(CB_PRICE_QUERY_PREFIX):]
    try:
        post_id = int(id_str)
    except ValueError:
        await query.answer("خطا در پردازش درخواست.", show_alert=True)
        return

    post = await get_pending_post(post_id)
    if post is None:
        await query.answer("اطلاعات محصول یافت نشد.", show_alert=True)
        return

    weight = post["weight"]
    fee = post["fee"]
    profit = post.get("profit", 0)
    product_name = post["product_name"]
    product_code = post["product_code"]

    try:
        price_per_gram = await get_active_price()
    except ValueError as exc:
        await query.answer(f"⚠️ {exc}", show_alert=True)
        return

    from templates.message_template import format_price
    final_price = int(weight * price_per_gram * (1 + fee / 100) * (1 + profit / 100))

    await query.answer(
        f"✨ {product_name}\n"
        f"وزن: {weight} گرم\n"
        f"هر گرم ۱۸ عیار: {format_price(price_per_gram)} تومان\n"
        f"قیمت نهایی: {format_price(final_price)} تومان",
        show_alert=True,
    )

# ---------------------------------------------------------------------------
# Build and return the ConversationHandler
# ---------------------------------------------------------------------------

def build_post_creator_handler() -> ConversationHandler:
    return ConversationHandler(
        entry_points=[
            CommandHandler("newpost", newpost_start),
            MessageHandler(filters.TEXT & filters.Regex(r"^📝 پست جدید$"), newpost_start),
        ],        states={
            ASK_NAME: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, ask_weight)
            ],
            ASK_WEIGHT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, ask_size)
            ],
            ASK_SIZE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, ask_fee)
            ],
            ASK_FEE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, ask_code)
            ],
            ASK_PROFIT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, ask_code_after_profit)
            ],
            ASK_CODE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, ask_media)
            ],
            ASK_MEDIA: [
                MessageHandler(filters.PHOTO | filters.VIDEO, receive_media)
            ],
            PREVIEW: [
                CallbackQueryHandler(preview_callback, pattern=f"^{CB_CONFIRM}$"),
                CallbackQueryHandler(preview_callback, pattern=f"^{CB_CONFIRM_ALL}$"),
                CallbackQueryHandler(preview_callback, pattern=f"^{CB_CONFIRM_BOTH}$"),
                CallbackQueryHandler(preview_callback, pattern=f"^{CB_CONFIRM_CHANNEL}$"),
                CallbackQueryHandler(preview_callback, pattern=f"^{CB_CONFIRM_BALE}$"),
                CallbackQueryHandler(preview_callback, pattern=f"^{CB_CONFIRM_WEBSITE}$"),
                CallbackQueryHandler(preview_callback, pattern=f"^{CB_EDIT}$"),
                CallbackQueryHandler(preview_callback, pattern=f"^{CB_CANCEL}$"),
                CallbackQueryHandler(preview_callback, pattern=r"^preview_price$"),
            ],
            EDIT_FIELD: [
                CallbackQueryHandler(
                    edit_field_callback,
                    pattern=f"^{CB_EDIT_FIELD_PREFIX}",
                )
            ],
            EDIT_VALUE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, edit_value_text),
                MessageHandler(filters.PHOTO | filters.VIDEO, edit_value_media),
            ],
            SELECT_CATEGORY: [
                CallbackQueryHandler(
                    cat_nav_callback,
                    pattern=rf"^{CB_CAT_NAV_PREFIX}",
                ),
                CallbackQueryHandler(
                    category_callback,
                    pattern=rf"^({CB_CATEGORY_PREFIX}|{CB_SKIP_CATEGORY})",
                ),
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel_command)],
        allow_reentry=True,
        per_chat=True,
        per_user=True,
        per_message=False,
    )
