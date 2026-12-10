import aiosqlite
import os

DB_PATH = os.path.join(os.path.dirname(__file__), "settings.db")


async def init_db() -> None:
    """Create the settings and pending_posts tables; insert defaults if not present."""
    from config import CHANNEL_ID, ADMIN_IDS

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS settings (
                key   TEXT PRIMARY KEY,
                value TEXT
            )
            """
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS pending_posts (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                weight       REAL    NOT NULL,
                fee          REAL    NOT NULL,
                profit       REAL    NOT NULL DEFAULT 0,
                product_name TEXT    NOT NULL,
                product_code TEXT    NOT NULL
            )
            """
        )
        # Add profit column if it doesn't exist (migration for existing DBs)
        try:
            await db.execute("ALTER TABLE pending_posts ADD COLUMN profit REAL NOT NULL DEFAULT 0")
        except Exception:
            pass
        await db.commit()

        defaults = {
            "source": "deligold",
            "products_url": "https://maarble.ir",
            "channel_id": CHANNEL_ID,
            "admin_ids": ",".join(str(i) for i in ADMIN_IDS),
            "order_id": "@maarble_co",
            "phone1": "021-22710514",
            "phone2": "09355300000",
            "address": "تهران، تجریش، پاساژ قائم، طبقه G2 ، پلاک ۲۲۷",
            "shipping_note": "ارسال رایگان برای خرید بالای ۲۵ گرم",
            "instagram": "instagram.com/maarble.ir",
            "website": "maarble.ir",
            "website_post_enabled": "0",
            "website_url": "",
            "website_api_key": "",
            "website_public_url": "",
            "bale_token": "",
            "bale_channel_id": "",
            "bale_enabled": "0",
            # Section toggles (1=show, 0=hide)
            "show_order_id": "1",
            "show_phone1": "1",
            "show_phone2": "1",
            "show_address": "1",
            "show_shipping": "1",
            "show_instagram": "1",
            "show_website": "1",
            "show_size": "1",
            "show_profit": "1",
        }
        for key, value in defaults.items():
            await db.execute(
                "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
                (key, value),
            )
        await db.commit()


async def get_setting(key: str) -> str:
    """Return the value for key, or empty string if missing."""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT value FROM settings WHERE key = ?", (key,)
        ) as cursor:
            row = await cursor.fetchone()
            return row[0] if row else ""


async def set_setting(key: str, value: str) -> None:
    """Upsert a setting."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
        await db.commit()


async def save_pending_post(
    weight: float, fee: float, profit: float, product_name: str, product_code: str
) -> int:
    """Insert a pending post and return its auto-increment ID."""
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "INSERT INTO pending_posts (weight, fee, profit, product_name, product_code) "
            "VALUES (?, ?, ?, ?, ?)",
            (weight, fee, profit, product_name, product_code),
        )
        await db.commit()
        return cursor.lastrowid


async def get_pending_post(post_id: int) -> dict | None:
    """Return the pending post row as a dict, or None if not found."""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT weight, fee, profit, product_name, product_code "
            "FROM pending_posts WHERE id = ?",
            (post_id,),
        ) as cursor:
            row = await cursor.fetchone()
            if row is None:
                return None
            return {
                "weight": row[0],
                "fee": row[1],
                "profit": row[2],
                "product_name": row[3],
                "product_code": row[4],
            }

# Alias for use outside handlers
get_pending_post_public = get_pending_post
