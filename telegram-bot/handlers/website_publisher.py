"""
Handles all HTTP communication between the bot and the delly-gold website.

Three public helpers:
  fetch_categories(website_url, api_key) -> list[dict]
  upload_media(website_url, api_key, file_bytes, filename) -> str
  create_product(website_url, api_key, payload) -> dict
"""

import logging
import ssl
from typing import Any

import aiohttp

logger = logging.getLogger(__name__)

# Connector that works for both http:// and https:// without enforcing SSL
_CONNECTOR = aiohttp.TCPConnector(ssl=False)


def _session() -> aiohttp.ClientSession:
    """Return a ClientSession with SSL verification disabled (supports http://)."""
    return aiohttp.ClientSession(connector=aiohttp.TCPConnector(ssl=False))


async def fetch_categories(website_url: str, api_key: str) -> list[dict]:
    """Return a list of {id, name} dicts from GET {website_url}/api/categories."""
    url = f"{website_url.rstrip('/')}/api/categories"
    try:
        async with _session() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                resp.raise_for_status()
                data = await resp.json()
                # The endpoint returns { success, data: [...] } or a plain list
                if isinstance(data, list):
                    rows = data
                elif isinstance(data, dict) and "data" in data:
                    rows = data["data"]
                else:
                    rows = []
                return [
                    {
                        "id": str(row.get("id", "")),
                        "name": str(row.get("name", "")),
                        "parent_id": row.get("parent_id") or None,
                        "child_count": int(row.get("child_count") or 0),
                    }
                    for row in rows
                    if row.get("id") and row.get("name")
                ]
    except Exception as exc:
        logger.error("fetch_categories failed: %s", exc)
        raise


async def upload_media(
    website_url: str, api_key: str, file_bytes: bytes, filename: str
) -> str:
    """
    Upload a file to {website_url}/api/admin/upload using the X-Bot-Key header.
    Returns the uploaded file URL string (e.g. /api/uploads/xxx.jpg).
    """
    url = f"{website_url.rstrip('/')}/api/admin/upload"
    headers = {"X-Bot-Key": api_key}
    try:
        async with _session() as session:
            form = aiohttp.FormData()
            form.add_field(
                "file",
                file_bytes,
                filename=filename,
                content_type=_guess_mime(filename),
            )
            async with session.post(
                url,
                data=form,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=60),
            ) as resp:
                resp.raise_for_status()
                data: dict[str, Any] = await resp.json()
                # Response: { success: true, data: { url, name } }
                file_url: str = data["data"]["url"]
                return file_url
    except Exception as exc:
        logger.error("upload_media failed: %s", exc)
        raise


async def create_product(
    website_url: str, api_key: str, payload: dict
) -> dict:
    """
    POST the product payload to {website_url}/api/bot/products.
    Returns { id, slug } on success.
    """
    url = f"{website_url.rstrip('/')}/api/bot/products"
    headers = {
        "X-Bot-Key": api_key,
        "Content-Type": "application/json",
    }
    try:
        async with _session() as session:
            async with session.post(
                url,
                json=payload,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp:
                resp.raise_for_status()
                return await resp.json()
    except Exception as exc:
        logger.error("create_product failed: %s", exc)
        raise


def _guess_mime(filename: str) -> str:
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    return {
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "png": "image/png",
        "webp": "image/webp",
        "gif": "image/gif",
        "mp4": "video/mp4",
        "webm": "video/webm",
        "mov": "video/quicktime",
    }.get(ext, "application/octet-stream")
