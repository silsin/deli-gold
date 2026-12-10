"""
Bale messenger publisher.
Bale's bot API is identical to Telegram's but uses a different base URL.
We call it directly via aiohttp since python-telegram-bot doesn't support Bale.
"""

import logging
import aiohttp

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


async def send_photo(token: str, chat_id: str, photo_file_id: str, caption: str, reply_markup: dict = None) -> dict:
    kwargs = dict(chat_id=chat_id, photo=photo_file_id, caption=caption)
    if reply_markup:
        kwargs["reply_markup"] = reply_markup
    return await _call(token, "sendPhoto", **kwargs)


async def send_video(token: str, chat_id: str, video_file_id: str, caption: str, reply_markup: dict = None) -> dict:
    kwargs = dict(chat_id=chat_id, video=video_file_id, caption=caption)
    if reply_markup:
        kwargs["reply_markup"] = reply_markup
    return await _call(token, "sendVideo", **kwargs)


async def send_message(token: str, chat_id: str, text: str, reply_markup: dict = None) -> dict:
    kwargs = dict(chat_id=chat_id, text=text)
    if reply_markup:
        kwargs["reply_markup"] = reply_markup
    return await _call(token, "sendMessage", **kwargs)
