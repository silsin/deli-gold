# Website Integration Investigation Report
## "Post to Website" Feature for the Deligold Telegram Bot

---

## Summary Answers

| Question | Answer |
|---|---|
| Existing products/catalog concept? | **Yes — fully built** in `delly-gold` (Next.js). The `products` table with categories, pricing, images, variants, reviews, and admin CRUD already exists. The NestJS `delly-api` has **no** products concept at all. |
| Where to add the product API? | **delly-gold** (`d:\deligold\delly-gold`), not delly-api. The website's own Next.js API routes talk to the SQLite DB directly via `src/lib/db.ts`. A new bot-facing POST endpoint goes in `src/app/api/bot/products/route.ts`. |
| Global API prefix? | **delly-gold has none** — Next.js routes are at `/api/...`. **delly-api has none** — routes are at `/auth`, `/users`, `/market`, `/stores`, etc. on port **7456** (read from `main.ts`). |
| Auth roles for creating products? | **delly-gold**: `role = "ADMIN"` (guarded by `requireAdmin()` in `src/lib/auth.ts`). **delly-api**: not relevant for the website feature. |
| Product fields needed? | All fields from the brief map cleanly onto the existing `products` table (see section 4). |
| Product listing for the website? | Already exists at `/products` page and `/products/[slug]` detail page in delly-gold. No new page is needed; posts from the bot just appear there automatically. |

---

## 1. The Two Applications

### 1.1 delly-api (NestJS, port 7456)

**File:** `d:\deligold\delly-api\src\main.ts`

```
const port = Number(process.env.PORT ?? 7456);
await app.listen(port, '0.0.0.0');
```

No `setGlobalPrefix` call — routes have no `/api` prefix.

**Modules and routes discovered:**

| Module | Controller prefix | Key routes |
|---|---|---|
| auth | `/auth` | `POST /auth/register`, `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout`, `GET /auth/me` |
| users | `/users` | `GET /users/me`, `PATCH /users/me`, `GET /users`, `POST /users`, `POST /users/:id/verify`, `POST /users/:id/role`, `POST /users/:id/status` |
| market | `/market` | `GET /market/board` (public — live gold price) |
| wallets | `/wallet` | `POST /wallet/deposits`, `GET /wallet/deposits`, `POST /wallet/withdrawals`, `GET /wallet/withdrawals`, `GET /wallet/pending`, `POST /wallet/deposits/:id/approve`, `POST /wallet/deposits/:id/reject`, `POST /wallet/withdrawals/:id/approve`, `POST /wallet/withdrawals/:id/reject` |
| trading | `/trade` | `GET /trade/wallet`, `GET /trade/positions`, `GET /trade/orders`, `GET /trade/orders/:id`, `POST /trade/orders`, `POST /trade/orders/:id/receipt`, `GET /trade/review-queue`, `POST /trade/orders/:id/review`, `POST /trade/orders/:id/fulfill` |
| accounting | *(no controller)* | Provides services to other modules |
| reports | `/reports` | `GET /reports/trial-balance`, `GET /reports/trades` |
| stores | `/stores` | `GET /stores`, `POST /stores`, `POST /stores/:id/move`, `GET /stores/:id/movements` |

**Authentication:** JWT Bearer tokens. `JwtAuthGuard` + `RolesGuard` registered globally in `AppModule`. Every route is private by default; only `@Public()` routes skip auth. Four roles with numeric rank:

```
SUPER_ADMIN: 40
BROKER_ADMIN: 30
BROKER_MANAGER: 20
CUSTOMER: 10
```

The `@Roles()` decorator sets a floor — any role at or above passes.

**Prisma models:** `User`, `Broker`, `Store`, `Session`, `Wallet`, `Position`, `Order`, `Convert`, `Deposit`, `Withdrawal`, `Account`, `LedgerEntry`, `LedgerLine`, `StoreHolding`, `StoreMovement`, `AuditLog`, `RoleChange`.

**No products/catalog model exists in delly-api.** The schema is a gold-trading ledger platform, not a retail storefront.

---

### 1.2 delly-gold (Next.js 16, Node 22+)

**Framework:** Next.js App Router, TypeScript, Node's built-in `DatabaseSync` SQLite (no Prisma CLI needed).  
**Database path:** resolved from `DATABASE_URL` env var or `./prisma/dev.db`.

#### Existing pages and routes

| URL | Purpose |
|---|---|
| `/` | Homepage with sliders, showcases, featured products |
| `/products` | Full product catalog with category filter, search, sort, pagination |
| `/products/[slug]` | Product detail page with gallery, pricing, cart, reviews |
| `/admin/products` | Admin CRUD for products |
| `/admin/categories` | Category tree management |
| `/admin/settings` | Site-wide settings (contact info, pricing config, Telegram config) |
| `/api/products` | `GET` (list) / `POST` (create, admin-only) |
| `/api/products/[id]` | `GET` / `PUT` / `DELETE` |
| `/api/categories` | `GET` / `POST` |
| `/api/admin/settings` | `GET` / `POST` for all settings keys |
| `/api/admin/telegram` | Telegram bot webhook connect/disconnect |
| `/api/telegram` | Incoming webhook endpoint (`POST`) |
| `/api/admin/upload` | File upload → `/public/uploads/` |

#### Products table schema (from `src/lib/db.ts`)

The `products` table was built incrementally via `ensureColumns` guards. Its full column set:

```sql
id              TEXT PRIMARY KEY
name            TEXT
slug            TEXT UNIQUE
description     TEXT
price           REAL           -- base price (Toman)
weight          REAL           -- grams
karat           INTEGER        -- 18/21/24
stock           INTEGER
images          TEXT           -- JSON array of URL strings
videos          TEXT           -- JSON array of URL strings
featured        INTEGER        -- 0/1
published       INTEGER        -- 0/1
express_shipping INTEGER       -- 0/1
low_wage        INTEGER        -- 0/1
coin            INTEGER        -- 0/1 (سکه و آبشده)
new_arrival     INTEGER        -- 0/1
variants        TEXT           -- JSON [{id,weight,price,stock}]
specs           TEXT           -- JSON [{label,value}]
ajrat_percent   REAL           -- nullable, product-override fee %
ajrat_fixed     REAL           -- nullable, fixed fee per gram
ajrat_override  INTEGER        -- 0/1
fixed_price     INTEGER        -- 0/1 (exempt from live pricing)
category_id     TEXT           -- FK → categories.id
created_at      TEXT
updated_at      TEXT
```

#### Categories table

```sql
id          TEXT PRIMARY KEY
name        TEXT
slug        TEXT UNIQUE
description TEXT
image       TEXT
parent_id   TEXT               -- nullable, FK self-reference (tree)
created_at  TEXT
```

#### Authentication in delly-gold

`src/lib/auth.ts` — JWT from `httpOnly` cookie or `Authorization: Bearer` header. Only two roles: `"ADMIN"` and `"CUSTOMER"`. The `requireAdmin()` function checks `role === "ADMIN"`.

---

### 1.3 delly-pwa

Only two files exist (`fw.js` and `wse...`). This is a stub / build artifact, not a working frontend. All real frontend work is in `delly-gold`.

---

## 2. The Telegram Bot (current state)

**File:** `d:\deligold\telegram-bot\`  
**Runtime:** Python 3, `python-telegram-bot==20.7`, `aiosqlite==0.19.0`.  
**Own database:** `telegram-bot/database/settings.db` (SQLite, separate from delly-gold's DB).

### Current post creation flow (`handlers/post_creator.py`)

1. Admin presses "📝 پست جدید" keyboard button
2. Bot walks through: **product_name → weight → size → fee% → product_code → media**
3. Preview shown with confirm/edit/cancel buttons
4. On confirm: post sent to Telegram channel; `save_pending_post` saves minimal data (weight, fee, name, code) to `pending_posts` table

### Current settings stored in bot's SQLite (`database/db.py`)

`source`, `products_url`, `channel_id`, `admin_ids`, `order_id`, `phone1`, `phone2`, `address`, `shipping_note`, `instagram`, `website`

### What is **not** present yet

- No "post to website" toggle or option
- No HTTP call from the bot to any website API
- No section/category selection step
- No `website_api_url` or `website_api_key` setting in the bot's DB

---

## 3. Field Mapping: Bot Post → Website Product

The brief asks for these fields: `name, weight, size, fee_percent, product_code, price_per_gram, final_price, media_url, section/category, created_at`.

| Bot field (user_data) | Website DB column | Notes |
|---|---|---|
| `product_name` | `name` | Direct |
| `weight` | `weight` | REAL, already a float |
| `size` | `specs` JSON | Store as `[{"label":"سایز","value":"..."}]` |
| `fee` | `ajrat_percent` + `ajrat_override=1` | The bot's fee% maps to the product's override |
| `product_code` | `specs` JSON | Store as `{"label":"کد محصول","value":"..."}` or as a slug suffix |
| `price_per_gram` | Not stored directly | Calculated at render time via `calcFinalPrice`; store in `specs` for display if wanted |
| `final_price` | `price` | The base price to store (weight × price_per_gram, without fee) |
| media file_id | `images` or `videos` JSON array | The bot must download/upload the file to delly-gold's `/api/admin/upload` and store the returned URL |
| `section/category` | `category_id` | Bot prompts admin to pick a category by name; maps to `categories.id` |
| `created_at` | Auto-set by SQLite `datetime('now')` | No action needed |

**Key insight:** `price` in the products table is the *base price* (grams × price_per_gram). The final price is derived at page render via `calcFinalPrice()`. So the bot should store `weight × price_per_gram` as `price`. The `ajrat_percent` override stores the fee %.

---

## 4. Cleanest Way to Add the Feature

### 4.1 New delly-gold API endpoint

Create `d:\deligold\delly-gold\src\app\api\bot\products\route.ts`.

This endpoint:
- Authenticates with a **shared secret** (`BOT_API_KEY` env var, checked via `X-Bot-Key` header) — **not** the admin JWT, since the bot runs on a separate server.
- Accepts `POST` with JSON: `{ name, weight, karat, ajrat_percent, price, slug, category_id, images, specs, published }`.
- Calls `products.create(...)` using the same DB layer already in `src/lib/db.ts`.
- Returns the created product's `id` and `slug` so the bot can optionally send a "view on website" link.

No new Prisma migration needed — the table already has all required columns.

### 4.2 New bot setting: `website_post_enabled`

Add a new settings key in the bot's SQLite:

```
website_post_enabled  TEXT  ("0" or "1")
website_url           TEXT  (e.g. "https://deligold.ir")
website_api_key       TEXT  (shared secret matching BOT_API_KEY in delly-gold .env)
```

Wire these into `handlers/admin.py`:
- New toggle button "🌐 ارسال به سایت" in the settings menu.
- New text-entry prompts for `website_url` and `website_api_key`.

### 4.3 Modified post confirmation flow

After the existing `_confirm_and_publish` succeeds (channel send), if `website_post_enabled == "1"`:

1. **Ask for category:** Send the admin an inline keyboard listing all categories fetched from `GET /api/categories` on delly-gold. Admin picks one.
2. **Upload media:** Download the Telegram file using `bot.get_file(file_id)`, then HTTP `POST` to `/api/admin/upload` (multipart, with the `X-Bot-Key` header). Store the returned URL.
3. **Create product:** HTTP `POST` to `/api/bot/products` with the assembled payload.
4. Confirm: "✅ محصول در سایت ثبت شد — /products/[slug]"

### 4.4 What stays untouched

- The existing channel-post flow is unchanged — the website posting is an **opt-in addendum** that runs only when `website_post_enabled == "1"` and only after a successful channel send.
- All existing `delly-api` modules are untouched — this feature lives entirely in the bot + delly-gold.
- Existing admin settings in the bot remain; new keys are appended.

---

## 5. What a Product Listing Page Needs to Show

The `/products/[slug]` page already renders:
- Product name, weight, karat
- Gallery (images + video preview)
- Final price (calculated live from gold rate + fee override)
- Product code and size from `specs` JSON
- Category breadcrumb
- Stock status ("ناموجود")
- Add to cart button
- Customer reviews

A bot-created product will appear there automatically as long as `published = 1` and the slug, name, weight, price, and `category_id` are set.

---

## 6. Conclusions and Recommendations

### Do

1. **Add the endpoint in delly-gold, not delly-api.** delly-gold is the website; delly-api is the trading ledger. They share no code and use different DBs.
2. **Use a shared API key** for bot → website auth (`X-Bot-Key` header) rather than trying to get a JWT from delly-gold's login route. The bot is a background service and cannot do interactive auth.
3. **Re-use the existing category list** from `GET /api/categories` (already public — no auth needed) for the category selection inline keyboard in the bot.
4. **Store `weight × price_per_gram` as `price`** and `fee` as `ajrat_percent` with `ajrat_override=1`. This integrates cleanly with `calcFinalPrice()`.
5. **Upload media to delly-gold's `/api/admin/upload`** before creating the product record. Store the returned `/api/uploads/...` URL in the `images` JSON array.
6. **Make website posting opt-in** via a toggle in `/settings`. First run with it disabled (default `"0"`) so existing admins see no behaviour change.

### Avoid

- Do not add a products model to delly-api. It is a trading ledger, not a storefront. Mixing concerns would require a migration and risk the double-entry invariants.
- Do not reuse the delly-gold admin JWT for the bot. JWT expiry and httpOnly-cookie mechanics make it unsuitable for a server-to-server call.
- Do not send the bot's `media_file_id` to delly-gold — Telegram file IDs are bot-scoped and expire. Download the file in the bot, upload it to delly-gold's upload endpoint, and store the resulting URL.

---

## 7. Files to Create / Modify

| File | Action | Purpose |
|---|---|---|
| `delly-gold/src/app/api/bot/products/route.ts` | **Create** | Bot-facing product creation endpoint |
| `delly-gold/.env` | **Edit** | Add `BOT_API_KEY=<secret>` |
| `telegram-bot/database/db.py` | **Edit** | Add `website_post_enabled`, `website_url`, `website_api_key` defaults; add `get_categories_from_website()` helper |
| `telegram-bot/handlers/admin.py` | **Edit** | Add toggle + URL + key settings |
| `telegram-bot/handlers/post_creator.py` | **Edit** | Add optional category-select step + website POST after channel send |
| `telegram-bot/handlers/website_publisher.py` | **Create** | Encapsulate the HTTP upload + product create calls |

No schema migration needed in delly-gold — the existing `products` table has all required columns.  
No changes to delly-api.
