# Code Review — Deligold Telegram Bot

## Evidence

- All required files are present (verified via directory listing).
- Python 3.13 `.pyc` files exist for every module, confirming all files compile without syntax errors.
- No dedicated test suite was included; review is based on static analysis of the source.

---

## Findings

### BLOCKER — `استعلام قیمت لحظه‌ای` callback_data exceeds Telegram's 64-byte limit

**File:** `handlers/post_creator.py`, lines 185–210 (`_confirm_and_publish`)

**Mechanism:**

The price-query button is built by serialising weight, fee, product name, and product code into a compact JSON string prefixed with `pq:` and used as `callback_data`.

```python
pq_payload = json.dumps(
    {"w": float(data["weight"]), "f": float(data["fee"]),
     "n": data["product_name"], "c": data["product_code"]},
    ensure_ascii=False, separators=(",", ":"),
)
if len(pq_payload.encode()) > 60:
    pq_payload = json.dumps(
        {"w": ..., "n": data["product_name"][:20], "c": data["product_code"][:15]},
        ...
    )
cb_pq = CB_PRICE_QUERY_PREFIX + pq_payload   # "pq:" + payload
```

Telegram enforces a hard limit of 64 bytes on `callback_data`. Measured with the exact product name from the user's own template (`دستبند رزگلد طرح میخ`, 20 Persian chars):

```
Full payload bytes:      79  (> 60, so truncation path is taken)
Truncated payload bytes: 79  (name was already 20 chars, unchanged)
"pq:" + truncated:       82 bytes  — EXCEEDS 64-byte limit
```

The post-truncation payload is never re-checked. Each Persian character is 2 bytes in UTF-8, so 20 characters for `n` already contribute 40 bytes; combined with 15-char `c` (up to 30 bytes) and the JSON skeleton (~28 bytes), the truncated payload consistently exceeds 60 bytes for any realistic Persian product name.

**User-visible consequence:** Telegram rejects `send_photo`/`send_video`/`send_message` with a `BadRequest: BUTTON_DATA_INVALID` error when the post is published to the channel. The post is never sent, and the admin sees `❌ خطا در ارسال به کانال`.

**Correction:** Store product data in the database keyed by a short unique ID and embed only that ID in `callback_data`. For example:

```python
# In db.py: add a pending_post table, return an auto-increment id
post_id = await save_pending_post(weight, fee, product_name, product_code)
cb_pq = f"pq:{post_id}"   # e.g. "pq:42" — always < 64 bytes
```

Then in `price_query_callback`, read the full data back from the database using the ID.

---

## Other Observations (non-blocking)

**Admin IDs from `/settings` never take effect for access control**  
`handlers/post_creator.py:77–79` and `handlers/admin.py:44–46` both read `ADMIN_IDS` from `config`, which is loaded from `.env` at startup. The DB `admin_ids` value is stored and displayed in `/settings` but never consulted for access checks. Runtime changes have no effect until the bot is restarted with an updated `.env`. This is a gap in the settings feature but falls short of a blocker because the initial `.env`-based access control still works, and the requirement for "ADMIN_IDS users can use bot commands" is satisfied at startup.

**Fee line is slightly redundant**  
`templates/message_template.py:20`: `f"🔸بدون اجرت فقط با {fee}٪ درصد\n"` — `٪` (percent sign) followed by `درصد` (the word "percent") is redundant. This matches roughly what the original message showed but duplicates the percent indication.

**ConversationHandler, inline buttons, price calculation, Persian strings — all correct**  
- State machine (`ASK_NAME → … → ASK_MEDIA → PREVIEW → EDIT_FIELD → EDIT_VALUE → PREVIEW`) is correctly wired.
- Preview inline buttons (`✅ تایید و ارسال`, `✏️ ویرایش`, `❌ لغو`) are correctly defined and routed.
- `format_post` price formula: `final_price = int(weight × price_per_gram × (1 + fee/100))` matches the specification.
- Template fields match the required layout.
- All user-facing strings are in Persian.
- `requirements.txt` contains all required packages with pinned versions.
- `README.md` is in Persian with full setup instructions.
- Database path is `d:\deligold\telegram-bot\database\settings.db` as required.
