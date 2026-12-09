"""
Fetches the live 18-karat gold price per gram in Tomans.

Sources:
  - deligold : delly-gold's own gold-price endpoint (http://localhost:4200/api/admin/gold-price)
               This already fetches from akbarigold.ir or اتحادیه (estjt) based on admin settings.
  - akbari   : same endpoint (same source, label only differs)

The delly-gold endpoint is the authoritative price source for the whole platform.
"""

import aiohttp
from database.db import get_setting

DELLY_GOLD_PRICE_URL = "http://localhost:4200/api/admin/gold-price"


async def _fetch_from_delly_gold() -> int:
    """Fetch 18k gold price per gram in Tomans from delly-gold's price API."""
    async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(ssl=False)) as session:
        async with session.get(
            DELLY_GOLD_PRICE_URL,
            timeout=aiohttp.ClientTimeout(total=10)
        ) as resp:
            if resp.status != 200:
                raise ValueError(
                    f"سرور دلی گلد پاسخ {resp.status} برگرداند. لطفاً بعداً امتحان کنید."
                )
            data = await resp.json()

    if not data.get("success"):
        raise ValueError("دریافت قیمت از سرور ناموفق بود.")

    price = data.get("data", {}).get("price")
    if not price or not isinstance(price, (int, float)) or price <= 0:
        raise ValueError("قیمت طلای ۱۸ عیار در پاسخ سرور یافت نشد.")

    return int(price)


async def fetch_deligold_price() -> int:
    return await _fetch_from_delly_gold()


async def fetch_akbari_price() -> int:
    return await _fetch_from_delly_gold()


async def get_active_price() -> int:
    """
    Read the active price source from the database and return GOLD18 price.
    Raises ValueError with a Persian message on failure.
    """
    try:
        return await _fetch_from_delly_gold()
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(
            f"خطا در دریافت قیمت از سرور. لطفاً اتصال را بررسی کنید.\n({exc})"
        ) from exc
