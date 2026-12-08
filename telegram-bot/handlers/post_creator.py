"""
ConversationHandler for step-by-step post creation.

States:
  ASK_NAME → ASK_WEIGHT → ASK_SIZE → ASK_FEE → ASK_CODE → ASK_MEDIA
  → PREVIEW → (EDIT_FIELD → EDIT_VALUE → PREVIEW) | CONFIRM | CANCEL
"""

import logging

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Update,
    InputMediaPhoto,
    InputMediaVideo,
)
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
    ASK_CODE,
    ASK_MEDIA,
    PREVIEW,
    EDIT_FIELD,
    EDIT_VALUE,
) = range(9)

# Field metadata used for the edit menu
FIELDS = [
    ("product_name", "نام محصول"),
    ("weight", "وزن"),
    ("size", "سایز"),
    ("fee", "اجرت (درصد)"),
    ("product_code", "کد محصول"),
    ("media", "عکس / ویدیو"),
]

FIELD_KEYS = [f[0] for f in FIELDS]
FIELD_LABELS = {f[0]: f[1] for f in FIELDS}

# Callback data prefixes
CB_CONFIRM = "post:confirm"
CB_EDIT = "post:edit"
CB_CANCEL = "post:cancel"
CB_EDIT_FIELD_PREFIX = "post:editfield:"
CB_PRICE_QUERY_PREFIX = "pq:"        # used on published posts
CB_PRODUCTS_BTN = "products_link"    # handled in bot.py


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
        price_per_gram=price_per_gram,
        product_code=data["product_code"],
    )

    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("✅ تایید و ارسال", callback_data=CB_CONFIRM),
                InlineKeyboardButton("✏️ ویرایش", callback_data=CB_EDIT),
            ],
            [InlineKeyboardButton("❌ لغو", callback_data=CB_CANCEL)],
            [InlineKeyboardButton("استعلام قیمت لحظه‌ای 💰", callback_data="preview_price")],
            [InlineKeyboardButton("محصولات دیگر 🛍", url=await get_setting("products_url") or "https://maarble.ir")],
        ]
    )

    media_type = data.get("media_type")
    file_id = data.get("media_file_id")

    if media_type == "photo" and file_id:
        await update.effective_message.reply_photo(
            photo=file_id,
            caption=f"📋 پیش‌نمایش پست:\n\n{text}",
            reply_markup=keyboard,
        )
    elif media_type == "video" and file_id:
        await update.effective_message.reply_video(
            video=file_id,
            caption=f"📋 پیش‌نمایش پست:\n\n{text}",
            reply_markup=keyboard,
        )
    else:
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
    # Normalise Persian decimal separator
    fee_text = fee_text.replace("٫", ".").replace("،", "")
    try:
        float(fee_text)
    except ValueError:
        await update.message.reply_text("❌ اجرت باید یک عدد باشد. مجدداً وارد کنید:")
        return ASK_FEE
    context.user_data["fee"] = fee_text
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
    await query.answer()
    data_str = query.data

    if data_str == CB_CONFIRM:
        return await _confirm_and_publish(update, context)

    if data_str == CB_EDIT:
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
        final_price = int(float(data["weight"]) * price_per_gram * (1 + float(data["fee"]) / 100))
        await query.answer(
            f"✨ {data['product_name']}\n"
            f"وزن: {data['weight']} گرم\n"
            f"فی: {format_price(price_per_gram)} تومان\n"
            f"قیمت نهایی: {format_price(final_price)} تومان",
            show_alert=True,
        )
        return PREVIEW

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
        product_name=data["product_name"],
        product_code=data["product_code"],
    )
    cb_pq = CB_PRICE_QUERY_PREFIX + str(post_id)  # e.g. "pq:42" — always < 64 bytes

    post_keyboard = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("استعلام قیمت لحظه‌ای 💰", callback_data=cb_pq)],
            [InlineKeyboardButton("محصولات دیگر 🛍", url=products_url)],
        ]
    )

    text = await format_post(
        product_name=data["product_name"],
        weight=float(data["weight"]),
        size=data["size"],
        fee=float(data["fee"]),
        price_per_gram=data.get("price_per_gram", 0),
        product_code=data["product_code"],
    )

    bot = query.get_bot()
    media_type = data.get("media_type")
    file_id = data.get("media_file_id")

    try:
        if media_type == "photo":
            await bot.send_photo(
                chat_id=channel_id,
                photo=file_id,
                caption=text,
                reply_markup=post_keyboard,
            )
        elif media_type == "video":
            await bot.send_video(
                chat_id=channel_id,
                video=file_id,
                caption=text,
                reply_markup=post_keyboard,
            )
        else:
            await bot.send_message(
                chat_id=channel_id,
                text=text,
                reply_markup=post_keyboard,
            )

        await query.message.reply_text("✅ پست با موفقیت در کانال منتشر شد!")
    except Exception as exc:
        logger.exception("Failed to publish post")
        await query.message.reply_text(f"❌ خطا در ارسال به کانال:\n{exc}")

    context.user_data.clear()
    return ConversationHandler.END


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
    # edit_message_text fails on photo/video messages — send a new message instead
    await query.message.reply_text(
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
    await query.message.reply_text("❌ ایجاد پست لغو شد.")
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
    await query.answer()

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
    product_name = post["product_name"]
    product_code = post["product_code"]

    try:
        price_per_gram = await get_active_price()
    except ValueError as exc:
        await context.bot.send_message(
            chat_id=query.from_user.id,
            text=f"⚠️ {exc}",
        )
        return

    from templates.message_template import format_price
    final_price = int(weight * price_per_gram * (1 + fee / 100))

    text = (
        f"💰 استعلام قیمت لحظه‌ای\n\n"
        f"✨ {product_name}\n"
        f"🔸 وزن: {weight} گرم\n"
        f"🔸 اجرت: {fee}٪\n"
        f"🔸 فی لحظه‌ای: {format_price(price_per_gram)} تومان\n"
        f"🔅 قیمت نهایی: {format_price(final_price)} تومان\n\n"
        f"🔑 کد محصول: {product_code}"
    )

    try:
        await context.bot.send_message(chat_id=query.from_user.id, text=text)
        await query.answer("قیمت لحظه‌ای برای شما ارسال شد ✅")
    except Exception:
        # User may not have started the bot — show as alert instead
        await query.answer(
            f"قیمت نهایی: {format_price(final_price)} تومان", show_alert=True
        )


# ---------------------------------------------------------------------------
# Build and return the ConversationHandler
# ---------------------------------------------------------------------------

def build_post_creator_handler() -> ConversationHandler:
    return ConversationHandler(
        entry_points=[
            CommandHandler("newpost", newpost_start),
            MessageHandler(filters.TEXT & filters.Regex(r"^📝 پست جدید$"), newpost_start),
        ],
        states={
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
            ASK_CODE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, ask_media)
            ],
            ASK_MEDIA: [
                MessageHandler(filters.PHOTO | filters.VIDEO, receive_media)
            ],
            PREVIEW: [
                CallbackQueryHandler(preview_callback, pattern=f"^{CB_CONFIRM}$"),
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
        },
        fallbacks=[CommandHandler("cancel", cancel_command)],
        allow_reentry=True,
    )
