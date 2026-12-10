"""
Bale messenger publisher.
Bale's bot API is identical to Telegram's but uses a different base URL.
We call it directly via aiohttp since python-telegram-bot doesn't support Bale.
"""

import logging
import aiohttp
import io

logger = logging.getLogger(__name__)

BALE_API_BASE = "https://tapi.bale.ai/bot{token}/{method}"


async def _call(token: str, method: str, **kwargs) -> dict:
    url = BALE_API_BASE.format(token=token, method=method)
    async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(ssl=False)) as session:
        async with session.post(url, json=kwargs, timeout=aiohttp.ClientTimeout(total=30)) as resp:
            data = await resp.json()
            if not data.get("ok"):
                raise ValueError(f"Bale API error: {data.get('description', 'unknown error')}")
            return data


async def _download_telegram_file(bot, file_id: str) -> tuple[bytes, str]:
    """Download a file from Telegram and return (bytes, filename)."""
    tg_file = await bot.get_file(file_id)
    file_bytes = bytes(await tg_file.download_as_bytearray())
    # Guess extension from file path
    path = tg_file.file_path or ""
    ext = path.rsplit(".", 1)[-1].lower() if "." in path else "jpg"
    return file_bytes, f"media.{ext}"


async def _send_with_file(token: str, method: str, field: str, file_bytes: bytes, filename: str, chat_id: str, caption: str, reply_markup: dict = None) -> dict:
    """Send a file by uploading bytes directly to Bale."""
    url = BALE_API_BASE.format(token=token, method=method)
    form = aiohttp.FormData()
    form.add_field("chat_id", str(chat_id))
    form.add_field("caption", caption)
    form.add_field(field, file_bytes, filename=filename)
    if reply_markup:
        import json
        form.add_field("reply_markup", json.dumps(reply_markup))
    async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(ssl=False)) as session:
        async with session.post(url, data=form, timeout=aiohttp.ClientTimeout(total=60)) as resp:
            data = await resp.json()
            if not data.get("ok"):
                raise ValueError(f"Bale API error: {data.get('description', 'unknown error')}")
            return data


async def send_photo(token: str, chat_id: str, file_bytes: bytes, filename: str, caption: str, reply_markup: dict = None) -> dict:
    return await _send_with_file(token, "sendPhoto", "photo", file_bytes, filename, chat_id, caption, reply_markup)


async def send_video(token: str, chat_id: str, file_bytes: bytes, filename: str, caption: str, reply_markup: dict = None) -> dict:
    return await _send_with_file(token, "sendVideo", "video", file_bytes, filename, chat_id, caption, reply_markup)


async def send_message(token: str, chat_id: str, text: str, reply_markup: dict = None) -> dict:
    kwargs = dict(chat_id=chat_id, text=text)
    if reply_markup:
        kwargs["reply_markup"] = reply_markup
    return await _call(token, "sendMessage", **kwargs)
