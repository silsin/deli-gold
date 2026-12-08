def format_price(amount: int) -> str:
    """Format an integer with comma separators, e.g. 25,871,462."""
    return f"{amount:,}"


def format_post(
    product_name: str,
    weight: float,
    size: str,
    fee: float,
    price_per_gram: int,
    product_code: str,
) -> str:
    """Return the fully formatted Persian post message."""
    final_price = int(weight * price_per_gram * (1 + fee / 100))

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
        f" سفارش: @maarble_co\n"
        f"📞 021-22710514\n"
        f"📞 09355300000\n"
        f"\n"
        f"📍تهران، تجریش، پاساژ قائم، طبقه G2 ، پلاک ۲۲۷\n"
        f"🚚 ارسال رایگان برای خرید بالای ۲۵ گرم\n"
        f"\n"
        f"📸 instagram.com/maarble.ir\n"
        f"🌐 maarble.ir"
    )
