# Bot اجرت / سود Investigation Report

## Summary

The Telegram bot collects **اجرت (fee/wage)** and **سود (profit)** as two separate percentage inputs from the admin during the "new post" conversation. Both are stored in the bot's SQLite database per post. The final price shown in the channel and in live price-query popups is calculated by a single multiplicative formula:

```
final_price = round( weight × price_per_gram × (1 + fee/100) × (1 + profit/100) )
```

**No base price, no intermediate value, no other field is auto-calculated or auto-filled from these two inputs.** The website receives `weight × price_per_gram` as `price` and `fee` as `ajrat_percent` — but it does **not** receive `profit` at all. The profit percentage is therefore a Telegram-channel-only concept: it inflates the price shown in the bot post but is silently dropped when the product is posted to the website.

---

## Evidence

### 1. Conversation flow — order of steps

**File:** `d:\deligold\telegram-bot\handlers\post_creator.py`, lines 1–13 (module docstring) and state constants at lines 33–45.

The states are defined in this order:

```
ASK_NAME → ASK_WEIGHT → ASK_SIZE → ASK_FEE → ASK_PROFIT → ASK_CODE → ASK_MEDIA → PREVIEW
```

The docstring still says `ASK_FEE → ASK_CODE` (outdated), but the implemented state machine is:

| Step | State constant | Handler function | Prompt shown to admin |
|------|---------------|------------------|-----------------------|
| 1 | `ASK_NAME` | `newpost_start` | "📝 نام محصول را وارد کنید:" |
| 2 | `ASK_WEIGHT` | `ask_weight` | "⚖️ وزن محصول را به گرم وارد کنید:" |
| 3 | `ASK_SIZE` | `ask_size` | "📏 سایز محصول را وارد کنید:" |
| 4 | `ASK_FEE` | `ask_fee` | "💰 درصد اجرت را وارد کنید (مثال: ۷.۵):" |
| 5 | `ASK_PROFIT` | `ask_code` ← misnamed | "📈 درصد سود را وارد کنید (مثال: ۳):" |
| 6 | `ASK_CODE` | `ask_code_after_profit` | "🔑 کد محصول را وارد کنید:" |
| 7 | `ASK_MEDIA` | `ask_media` | "🖼 عکس یا ویدیو محصول را ارسال کنید:" |
| 8 | `PREVIEW` | `_send_preview` | Preview message + confirm/edit/cancel buttons |

**Note on naming confusion:** The function named `ask_code` (lines 186–202) actually asks for اجرت and returns `ASK_FEE`. The function named `ask_code_after_profit` (lines 205–212) asks for the product code and returns `ASK_CODE`. The function names are inverted relative to what they do.

---

### 2. Input collection — اجرت

**File:** `d:\deligold\telegram-bot\handlers\post_creator.py`, lines 186–202 (`ask_fee` → receives fee from user; lines 193–200 receive it in the *next* handler called by `ASK_FEE`).

```python
# post_creator.py lines 186-202
async def ask_fee(update, context):
    context.user_data["size"] = update.message.text.strip()
    await update.message.reply_text("💰 درصد اجرت را وارد کنید (مثال: ۷.۵):")
    return ASK_FEE

# Lines 193-202 — the actual fee receiver (triggered by ASK_FEE state)
fee_text = update.message.text.strip().replace(",", ".")
fee_text = fee_text.replace("٫", ".").replace("،", "")
float(fee_text)                        # validation only
context.user_data["fee"] = fee_text    # stored as string; cast to float on use
return ASK_PROFIT
```

Stored in `context.user_data["fee"]` as a string (e.g., `"7.5"`). Later cast to `float`.

---

### 3. Input collection — سود

**File:** `d:\deligold\telegram-bot\handlers\post_creator.py`, lines 205–212 (`ask_code_after_profit`).

```python
# Lines 205-212
async def ask_code_after_profit(update, context):
    profit_text = update.message.text.strip().replace(",", ".").replace("٫", ".")
    float(profit_text)                       # validation only
    context.user_data["profit"] = profit_text
    await update.message.reply_text("🔑 کد محصول را وارد کنید:")
    return ASK_CODE
```

Stored in `context.user_data["profit"]` as a string. Defaults to `0` if absent:
```python
profit=float(data.get("profit", 0))
```

Both values are persisted in the bot's SQLite `pending_posts` table (for the live price-query button):

```python
# db.py – pending_posts schema:
#   weight REAL, fee REAL, profit REAL DEFAULT 0, product_name TEXT, product_code TEXT
await save_pending_post(weight=…, fee=…, profit=…, product_name=…, product_code=…)
```

---

### 4. Final price formula

The same formula appears in three places; all three are consistent.

#### 4a. Preview popup — "استعلام قیمت لحظه‌ای" button during creation

**File:** `post_creator.py`, lines 303–304

```python
profit = float(data.get("profit", 0))
final_price = int(float(data["weight"]) * price_per_gram * (1 + float(data["fee"]) / 100) * (1 + profit / 100))
```

#### 4b. Price-query callback on published posts (`pq:` button)

**File:** `post_creator.py`, lines 775–786

```python
weight = post["weight"]
fee    = post["fee"]
profit = post.get("profit", 0)
price_per_gram = await get_active_price()

final_price = int(weight * price_per_gram * (1 + fee / 100) * (1 + profit / 100))
```

#### 4c. `format_post` in the message template

**File:** `d:\deligold\telegram-bot\templates\message_template.py`, line ~56

```python
final_price = int(weight * price_per_gram * (1 + fee / 100) * (1 + profit / 100))
```

**Canonical formula:**

```
final_price = int( weight [g] × price_per_gram [TMN/g] × (1 + fee/100) × (1 + profit/100) )
```

Where:
- `weight` — grams, entered by admin
- `price_per_gram` — live 18k gold rate fetched from `http://localhost:4200/api/admin/gold-price`
- `fee` — اجرت percentage entered by admin (e.g., `7.5` means 7.5%)
- `profit` — سود percentage entered by admin (e.g., `3` means 3%)

The two multipliers are applied sequentially, so the combined markup over gold value is `(1 + fee/100) × (1 + profit/100) − 1`, not `(fee + profit)/100`.

For example: weight=5g, gold=4,000,000 TMN/g, fee=7%, profit=3%:
```
final_price = int(5 × 4,000,000 × 1.07 × 1.03) = int(22,042,000) = 22,042,000
```

---

### 5. What is displayed in the channel post

**File:** `message_template.py`, lines 60–78

```python
lines = [
    f"✨{product_name}",
    "",
    f"🔸 وزن: {weight} گرم",
]
# size shown if toggle on
lines.append(f"🔸بدون اجرت فقط با {fee}٪ درصد")   # اجرت shown as label
# profit shown only if toggle on AND profit > 0:
if await _on("show_profit") and profit > 0:
    lines.append(f"🔸 درصد سود: {profit}٪")
lines += [
    f"🔸 فی: {format_price(price_per_gram)} تومان",
    f"🔅 قیمت نهایی: {format_price(final_price)} تومان",
    f"🔑کد محصول : {product_code}",
]
```

The admin-controlled "نمایش/پنهان" toggle for `show_profit` determines whether the سود line appears in the post. اجرت always appears as a label ("بدون اجرت فقط با X٪ درصد").

---

### 6. Fields that are NOT auto-calculated from fee/profit

The following fields are entered directly by the admin; none is derived from fee or profit:
- `product_name` — text, manual
- `weight` — numeric, manual
- `size` — text, manual
- `product_code` — text, manual

The only computed value is `final_price`. No "base price" separate from `weight × price_per_gram` is ever surfaced to the admin.

---

### 7. What happens when posting to the website

**File:** `post_creator.py`, lines 579–600 (`_post_to_website`)

```python
price_per_gram = data.get("price_per_gram", 0)
weight         = float(data.get("weight", 0))
fee            = float(data.get("fee", 0))
base_price     = weight * price_per_gram   # fee applied at render time via ajrat_percent

payload = {
    "name":          data.get("product_name", ""),
    "slug":          slug,
    "weight":        weight,
    "karat":         18,
    "ajrat_percent": fee,          # ← fee sent as ajrat_percent
    "price":         base_price,   # ← weight × price_per_gram, NO profit
    "category_id":   category_id,
    "images":        […],
    "videos":        […],
    "specs":         […],
    "published":     1,
}
```

**Key observation:** `profit` is not sent to the website at all. The website receives:
- `price` = `weight × price_per_gram` (no fee, no profit — the fee is applied by the site's own `calcFinalPrice`)
- `ajrat_percent` = `fee` (the اجرت %)

The سود % disappears entirely when a product goes to the website.

---

### 8. Website pricing formula (for context)

**File:** `d:\deligold\delly-gold\src\lib\pricing.ts`

The website applies a different formula at render time:

```
basePrice = liveRate × weight × (karat / 18)   # when live_pricing_enabled = "1"
           OR stored product.price              # otherwise

ajrat    = basePrice × (markupPct / 100) + fixedFeePerGram × weight
tax      = ajrat × (taxPct / 100)              # when gold_tax_percent > 0
finalPrice = basePrice + ajrat + tax
```

Where `markupPct` comes from `ajrat_percent` on the product (when `ajrat_override = 1`), or from the global `gold_markup_percent` setting.

**The website has no concept of a separate سود %**. The bot's سود is a Telegram-only markup that the website does not know about.

---

## Conclusions and Recommendations

### Problem 1: سود is silently dropped on website posting

When an admin sets سود=3% in the bot and then posts to the website, the 3% profit markup is ignored. The website shows a lower price than the channel post. This is a silent inconsistency.

**Recommendation:** Add a `profit_percent` column to the website's `products` table (or fold it into the existing pricing formula). When the bot POSTs to `/api/bot/products`, send `profit` as a separate field. In `calcFinalPrice` on the website, apply it as a second multiplier:

```
finalPrice = (basePrice + ajrat + tax) × (1 + profitPct / 100)
```

Or, more simply, treat the bot's combined markup `(1 + fee/100) × (1 + profit/100) − 1` as a single effective `ajrat_percent` and send that to the website. No schema change required; the formula is fully self-contained.

**Simple interim fix (no schema change):** In `_post_to_website`, compute an effective combined fee and send it as `ajrat_percent`:

```python
effective_fee = ((1 + fee/100) * (1 + profit/100) - 1) * 100
payload["ajrat_percent"] = effective_fee
```

### Problem 2: Function naming is inverted

`ask_code` (line 186) asks for اجرت. `ask_code_after_profit` (line 205) asks for the product code. These names are swapped. The code works correctly but is confusing to maintain.

**Recommendation:** Rename:
- `ask_code` → `ask_profit` (it stores fee and transitions to `ASK_PROFIT`)
- `ask_code_after_profit` → `ask_code` (it stores profit and transitions to `ASK_CODE`)

### Problem 3: Module docstring states wrong flow

Line 5 of `post_creator.py` says `ASK_FEE → ASK_CODE → ASK_MEDIA`. The actual flow is `ASK_FEE → ASK_PROFIT → ASK_CODE → ASK_MEDIA`. Update the docstring.

### Problem 4: `_send_price_message` in bot.py ignores profit

**File:** `bot.py`, function `_send_price_message` (deep-link price query via `/start price_<id>`):

```python
final_price = int(weight * price_per_gram * (1 + fee / 100))  # profit missing!
```

This omits the profit multiplier, so deep-link price queries return a lower price than the inline `pq:` button. Consistent formula would be:

```python
profit = post.get("profit", 0)
final_price = int(weight * price_per_gram * (1 + fee / 100) * (1 + profit / 100))
```

### For the new "Easy" product addition mode (the original user request)

The bot's formula is the right model for the easy mode on the website:

1. Admin enters: **اجرت %** and **سود %** (the two inputs)
2. The site auto-calculates: `final_price = weight × live_rate × (1 + ajrat/100) × (1 + profit/100)`
3. The site stores: `ajrat_percent = fee`, `price = weight × current_rate` (or use live pricing), and either a new `profit_percent` column or the combined effective fee

The "Custom" mode remains the existing admin product form with all fields editable.

---

## File Citations

| File | Symbol / Lines | Relevance |
|------|---------------|-----------|
| `telegram-bot/handlers/post_creator.py` | Lines 33–45: state constants | Defines conversation step order |
| `telegram-bot/handlers/post_creator.py` | `ask_fee` (l.186–202) | Collects اجرت, stores in `user_data["fee"]` |
| `telegram-bot/handlers/post_creator.py` | `ask_code_after_profit` (l.205–212) | Collects سود, stores in `user_data["profit"]` |
| `telegram-bot/handlers/post_creator.py` | `preview_callback` (l.303–304) | First use of final price formula |
| `telegram-bot/handlers/post_creator.py` | `price_query_callback` (l.775–786) | Channel post price button formula |
| `telegram-bot/handlers/post_creator.py` | `_post_to_website` (l.579–600) | Website payload — سود omitted |
| `telegram-bot/templates/message_template.py` | `format_post` (~l.56) | Channel post text + final price formula |
| `telegram-bot/database/db.py` | `pending_posts` schema | Stores weight, fee, profit, name, code |
| `telegram-bot/bot.py` | `_send_price_message` | Deep-link price query — profit bug |
| `delly-gold/src/lib/pricing.ts` | `calcFinalPrice` | Website price formula (no profit concept) |
| `delly-gold/src/app/api/bot/products/route.ts` | `POST` handler | Receives fee as `ajrat_percent`, no profit |
