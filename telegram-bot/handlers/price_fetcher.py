"""
Fetches the live 18-karat gold price per gram in Tomans.

Sources:
  - deligold  : local API  http://localhost:3000/market/board  (field: quotes.GOLD18.price)
  - akbari    : same board, field: quotes.GOLD18.price  (fallback source label)

The local delly-api board endpoint is public (no auth required) and already
caches upstream prices for 30 s, so we just call it directly.
"""

import aiohttp
from database.db import get_setting

BOARD_URL = "http://localhost:3000/market/board"


async def fetch_deligold_price() -> int:
    """Fetch GOLD18 price per gram in Tomans from the local delly-api board."""
    async with aiohttp.ClientSession() as session:
        async with session.get(
            BOARD_URL, timeout=aiohttp.ClientTimeout(total=10)
        ) as resp:
            if resp.status != 200:
                raise ValueError(
                    f"سرور دلیگلد پاسخ {resp.status} برگرداند. لطفاً بعداً امتحان کنید."
                )
            data = await resp.json()

    quotes = data.get("quotes", {})
    gold18 = quotes.get("GOLD18", {})
    price = gold18.get("price")

    if not price or not isinstance(price, (int, float)) or price <= 0:
        raise ValueError(
            "قیمت طلای ۱۸ عیار در پاسخ سرور یافت نشد. لطفاً بعداً امتحان کنید."
        )

    return int(price)


async def fetch_akbari_price() -> int:
    """Akbari source uses the same local board (same upstream data)."""
    return await fetch_deligold_price()


async def get_active_price() -> int:
    """
    Read the active price source from the database and return GOLD18 price.
    Raises ValueError with a Persian message on failure.
    """
    source = await get_setting("source")
    source = (source or "deligold").lower().strip()

    try:
        if source == "akbari":
            return await fetch_akbari_price()
        return await fetch_deligold_price()
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(
            f"خطا در دریافت قیمت از سرور. لطفاً اتصال را بررسی کنید.\n({exc})"
        ) from exc
