"""
Fetches the live 18-karat gold price per gram in Tomans from two sources:
  - deligold  : https://deligold.ir
  - akbari    : https://akbariha.com  (primary) / https://akbari.com (fallback)

The HTML selectors are based on the known structure of these sites.
If the site layout changes, update the CSS selector constants below.
"""

import re
import aiohttp
from bs4 import BeautifulSoup

from database.db import get_setting

# ---------------------------------------------------------------------------
# Selector constants — update these if site markup changes
# ---------------------------------------------------------------------------

DELIGOLD_URL = "https://deligold.ir"
# deligold.ir shows 18k price in a <span> or <div> that contains the label
# "طلای 18 عیار" with the price in the adjacent element.
DELIGOLD_PRICE_SELECTOR = ".gold-price-18k, [data-metal='18k'], .price-18"

AKBARI_URLS = [
    "https://akbariha.com",
    "https://akbari.com",
]
# akbariha.com lists per-gram prices in a table; 18k row has عیار 18 or 750
AKBARI_PRICE_SELECTOR = ".price-row-18, [data-karat='18'], .gold18-price"

# Generic fallback: find a number near the text "۱۸ عیار" or "18 عیار"
LABEL_18K_PATTERN = re.compile(r"(۱۸\s*عیار|18\s*عیار|طلای\s*۱۸)", re.UNICODE)
# Matches numbers like 2,587,146 or ۲۵۸۷۱۴۶ (Persian/Arabic digits included)
PRICE_NUMBER_PATTERN = re.compile(
    r"[\d\u06F0-\u06F9][\d\u06F0-\u06F9,،\s]{4,}", re.UNICODE
)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "fa-IR,fa;q=0.9,en;q=0.8",
}


def _persian_to_int(text: str) -> int:
    """Convert a price string (possibly with Persian digits/commas) to int."""
    persian_digits = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")
    cleaned = text.translate(persian_digits)
    cleaned = re.sub(r"[^\d]", "", cleaned)
    return int(cleaned)


def _extract_price_near_label(soup: BeautifulSoup) -> int | None:
    """
    Generic extractor: find the text node matching the 18k label,
    then look for a price number in the same parent container.
    """
    for tag in soup.find_all(string=LABEL_18K_PATTERN):
        # Walk up to find a container with a price sibling
        container = tag.parent
        for _ in range(4):  # look up to 4 levels up
            if container is None:
                break
            text = container.get_text(" ", strip=True)
            matches = PRICE_NUMBER_PATTERN.findall(text)
            for m in matches:
                digits_only = re.sub(r"[^\d\u06F0-\u06F9]", "", m)
                if len(digits_only) >= 6:
                    try:
                        value = _persian_to_int(digits_only)
                        # Sanity: 18k price per gram in Tomans is roughly 1M–50M
                        if 500_000 <= value <= 100_000_000:
                            return value
                    except ValueError:
                        pass
            container = container.parent
    return None


async def fetch_deligold_price() -> int:
    """Scrape 18k gold price per gram in Tomans from deligold.ir."""
    async with aiohttp.ClientSession(headers=HEADERS) as session:
        async with session.get(DELIGOLD_URL, timeout=aiohttp.ClientTimeout(total=15)) as resp:
            resp.raise_for_status()
            html = await resp.text()

    soup = BeautifulSoup(html, "lxml")

    # Try CSS selector first
    for selector in DELIGOLD_PRICE_SELECTOR.split(", "):
        element = soup.select_one(selector.strip())
        if element:
            try:
                return _persian_to_int(element.get_text(strip=True))
            except (ValueError, TypeError):
                pass

    # Generic fallback
    price = _extract_price_near_label(soup)
    if price:
        return price

    raise ValueError("قیمت طلا از سایت دلیگلد یافت نشد. لطفاً بعداً امتحان کنید.")


async def fetch_akbari_price() -> int:
    """Scrape 18k gold price per gram in Tomans from akbariha.com."""
    last_error: Exception = ValueError("هیچ منبع اکباری در دسترس نیست.")

    async with aiohttp.ClientSession(headers=HEADERS) as session:
        for url in AKBARI_URLS:
            try:
                async with session.get(
                    url, timeout=aiohttp.ClientTimeout(total=15)
                ) as resp:
                    resp.raise_for_status()
                    html = await resp.text()

                soup = BeautifulSoup(html, "lxml")

                # Try CSS selector first
                for selector in AKBARI_PRICE_SELECTOR.split(", "):
                    element = soup.select_one(selector.strip())
                    if element:
                        try:
                            return _persian_to_int(element.get_text(strip=True))
                        except (ValueError, TypeError):
                            pass

                # Generic fallback
                price = _extract_price_near_label(soup)
                if price:
                    return price

            except Exception as exc:
                last_error = exc
                continue

    raise ValueError(
        f"قیمت طلا از سایت اکباری دریافت نشد. لطفاً بعداً امتحان کنید.\n"
        f"({last_error})"
    )


async def get_active_price() -> int:
    """
    Read the active price source from the database and call the matching fetcher.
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
        source_label = "اکباری" if source == "akbari" else "دلیگلد"
        raise ValueError(
            f"خطا در دریافت قیمت از {source_label}. لطفاً اتصال اینترنت را بررسی کنید.\n"
            f"({exc})"
        ) from exc
