from database.db import get_setting


def format_price(amount: int) -> str:
    """Format an integer with comma separators, e.g. 25,871,462."""
    return f"{amount:,}"


async def get_footer() -> str:
    """Fetch footer fields from DB and return formatted footer string."""
    order_id      = await get_setting("order_id")      or "@maarble_co"
    phone1        = await get_setting("phone1")        or "021-22710514"
    phone2        = await get_setting("phone2")        or "09355300000"
    address       = await get_setting("address")       or "تهران، تجریش، پاساژ قائم، طبقه G2 ، پلاک ۲۲۷"
    shipping_note = await get_setting("shipping_note") or "ارسال رایگان برای خرید بالای ۲۵ گرم"
    instagram     = await get_setting("instagram")     or "instagram.com/maarble.ir"
    website       = await get_setting("website")       or "maarble.ir"

    return (
        f" سفارش: {order_id}\n"
        f"📞 {phone1}\n"
        f"📞 {phone2}\n"
        f"\n"
        f"📍{address}\n"
        f"🚚 {shipping_note}\n"
        f"\n"
        f"📸 {instagram}\n"
        f"🌐 {website}"
    )


async def format_post(
    product_name: str,
    weight: float,
    size: str,
    fee: float,
    price_per_gram: int,
    product_code: str,
) -> str:
    """Return the fully formatted Persian post message."""
    final_price = int(weight * price_per_gram * (1 + fee / 100))
    footer = await get_footer()

    return (
        f"✨{product_name}\n"
        f"\n"
        f"🔸 وزن: {weight} گرم\n"
        f"🔸 سایز : {size}\n"
        f"🔸بدون اجرت فقط با {fee}٪ درصد\n"
        f"🔸 فی: {format_price(price_per_gram)} تومان\n"
        f"🔅 قیمت نهایی: {format_price(final_price)} تومان\n"
        f"\n"
        f"🔑کد محصول : {product_code}\n"
        f"{footer}"
    )
