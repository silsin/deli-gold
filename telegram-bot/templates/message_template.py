from database.db import get_setting


def format_price(amount: int) -> str:
    """Format an integer with comma separators, e.g. 25,871,462."""
    return f"{amount:,}"


async def _on(key: str) -> bool:
    """Return True if a section toggle is enabled (default on)."""
    val = await get_setting(key)
    return val != "0"


async def get_footer() -> str:
    """Fetch footer fields and toggles from DB and return formatted footer string."""
    lines = []

    if await _on("show_order_id"):
        order_id = await get_setting("order_id") or "@maarble_co"
        lines.append(f" سفارش: {order_id}")

    if await _on("show_phone1"):
        phone1 = await get_setting("phone1") or "021-22710514"
        lines.append(f"📞 {phone1}")

    if await _on("show_phone2"):
        phone2 = await get_setting("phone2") or "09355300000"
        lines.append(f"📞 {phone2}")

    if await _on("show_address"):
        address = await get_setting("address") or "تهران، تجریش، پاساژ قائم، طبقه G2 ، پلاک ۲۲۷"
        shipping_note = await get_setting("shipping_note") or "ارسال رایگان برای خرید بالای ۲۵ گرم"
        lines.append("")
        lines.append(f"📍{address}")
        if await _on("show_shipping"):
            lines.append(f"🚚 {shipping_note}")

    if await _on("show_instagram") or await _on("show_website"):
        lines.append("")
        if await _on("show_instagram"):
            instagram = await get_setting("instagram") or "instagram.com/maarble.ir"
            lines.append(f"📸 {instagram}")
        if await _on("show_website"):
            website = await get_setting("website") or "maarble.ir"
            lines.append(f"🌐 {website}")

    return "\n".join(lines)


async def format_post(
    product_name: str,
    weight: float,
    size: str,
    fee: float,
    profit: float,
    price_per_gram: int,
    product_code: str,
) -> str:
    """Return the fully formatted Persian post message."""
    final_price = int(weight * price_per_gram * (1 + fee / 100) * (1 + profit / 100))
    footer = await get_footer()

    lines = [
        f"✨{product_name}",
        "",
        f"🔸 وزن: {weight} گرم",
    ]

    if await _on("show_size"):
        lines.append(f"🔸 سایز : {size}")

    lines += [
        f"🔸بدون اجرت فقط با {fee}٪ درصد",
    ]

    if await _on("show_profit") and profit > 0:
        lines.append(f"🔸 درصد سود: {profit}٪")

    lines += [
        f"🔸 فی: {format_price(price_per_gram)} تومان",
        f"🔅 قیمت نهایی: {format_price(final_price)} تومان",
        "",
        f"🔑کد محصول : {product_code}",
    ]

    if footer:
        lines.append(footer)

    return "\n".join(lines)
