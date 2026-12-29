# Add Product Investigation — Deligold Site

## Summary

Adding a product on the Deligold site is an **admin-only operation** done through the UI at `/admin/products`. The admin clicks "افزودن محصول" (Add Product), fills in a modal form, and submits. The form posts to `POST /api/products`. Required fields are: **name**, **slug**, **base price**, **weight**, and **category**. Everything else is optional. There are no enum dropdowns except the category selector (populated dynamically from the database). The karat field is a free number input (not a dropdown). Images and videos are uploaded via `POST /api/admin/upload` to a local disk store.

---

## Evidence

### 1. Route that renders the admin UI

**File:** `delly-gold/src/app/admin/products/page.tsx`

This is a Next.js Client Component. The whole page is wrapped in `<AdminGuard>` which checks the admin JWT before rendering. The list view fetches `GET /api/products?adminMode=true` which bypasses the `published = 1` filter. Clicking "افزودن محصول" (line 291) opens a modal that renders the full create/edit form.

### 2. API route — create

**File:** `delly-gold/src/app/api/products/route.ts` — `POST` handler

```
POST /api/products
Content-Type: application/json
Cookie: auth_token=<admin JWT>
```

The handler calls `requireAdmin(req)` before doing anything. The body fields it reads and stores:

| Field | Type (JS) | Required | Notes |
|---|---|---|---|
| `name` | string | **Yes** | Trimmed. Error: "نام محصول الزامی است" |
| `slug` | string | **Yes** | Trimmed, must be unique. Error: "اسلاگ الزامی است" / 409 |
| `price` | number | **Yes** | Must be > 0. Error: "قیمت نامعتبر است" |
| `weight` | number | **Yes** | Must be > 0. Error: "وزن نامعتبر است" |
| `categoryId` | string | **Yes** | Foreign key into `categories`. Error: "دسته‌بندی الزامی است" |
| `description` | string \| null | No | Free text |
| `karat` | integer | No | Defaults to `18` if missing |
| `stock` | integer | No | Defaults to `0` |
| `images` | string[] | No | JSON array of URL strings; defaults to `[]` |
| `videos` | string[] | No | JSON array of URL strings; defaults to `[]` |
| `featured` | boolean | No | Default `false` |
| `published` | boolean | No | Default `true` |
| `express_shipping` | boolean | No | "ارسال فوری" flag; default `false` |
| `low_wage` | boolean | No | "کم اجرت" flag; default `false` |
| `coin` | boolean | No | "سکه و آبشده" flag; default `false` |
| `new_arrival` | boolean | No | "جدیدترین محصولات" flag; default `false` |
| `fixed_price` | boolean | No | Locks base price against live gold rate; default `false` |
| `ajrat_override` | boolean | No | Enable per-product wage; default `false` |
| `ajrat_percent` | number \| null | No | Only used when `ajrat_override` is true |
| `ajrat_fixed` | number \| null | No | Only used when `ajrat_override` is true |
| `variants` | array | No | Weight variant rows — each has `{id, weight, price, stock}` |
| `specs` | array | No | Spec table rows — each has `{label, value}` |

Source lines `POST /api/products/route.ts` lines 16–50.

### 3. API route — edit

**File:** `delly-gold/src/app/api/products/[id]/route.ts` — `PUT` handler

Same field set, but every field is optional (partial update). Also requires admin JWT.

### 4. API route — delete

**File:** `delly-gold/src/app/api/products/[id]/route.ts` — `DELETE` handler

Requires admin JWT. Also cleans up `special_offers` rows explicitly (in addition to the cascade).

### 5. Database model

**File:** `delly-gold/src/lib/db.ts` — `Product` interface and `products.create()`

The live schema is managed by `ensureSchema()` calls at startup (not purely by Prisma migrations). The SQLite `products` table columns are:

| Column | SQLite type | Default | Notes |
|---|---|---|---|
| `id` | TEXT PK | generated | 24-char hex |
| `name` | TEXT | — | — |
| `slug` | TEXT UNIQUE | — | — |
| `description` | TEXT | NULL | — |
| `price` | REAL | — | Base gold value |
| `weight` | REAL | — | Grams |
| `karat` | INTEGER | 18 | — |
| `stock` | INTEGER | 0 | — |
| `images` | TEXT | `'[]'` | JSON array of URL strings |
| `videos` | TEXT | `'[]'` | JSON array of URL strings |
| `featured` | INTEGER | 0 | 0/1 boolean |
| `published` | INTEGER | 0 | 0/1 boolean |
| `express_shipping` | INTEGER | 0 | added via `ensureProductExpressColumn` |
| `low_wage` | INTEGER | 0 | added via `ensureProductLowWageColumn` |
| `coin` | INTEGER | 0 | added via `ensureProductCoinColumn` |
| `new_arrival` | INTEGER | 0 | added via `ensureProductNewArrivalColumn` |
| `fixed_price` | INTEGER | 0 | added via `ensureProductFixedPriceColumn` |
| `variants` | TEXT | `'[]'` | JSON array of `{id,weight,price,stock}` |
| `specs` | TEXT | `'[]'` | JSON array of `{label,value}` |
| `ajrat_override` | INTEGER | 0 | — |
| `ajrat_percent` | REAL | NULL | — |
| `ajrat_fixed` | REAL | NULL | — |
| `category_id` | TEXT FK | — | References `categories(id)` |
| `created_at` | TEXT | `datetime('now')` | — |
| `updated_at` | TEXT | `datetime('now')` | — |

The Prisma `schema.prisma` is an older snapshot that does not include the columns added by the runtime guards (`express_shipping`, `low_wage`, `coin`, `new_arrival`, `fixed_price`, `variants`, `specs`). The authoritative schema is in `db.ts`.

### 6. The admin form UI — field-by-field walkthrough

**File:** `delly-gold/src/app/admin/products/page.tsx`

The modal form is laid out in sections:

**Section: تصاویر محصول (Product Images)**
- File picker (`<input type="file" accept="image/*" multiple>`): uploads via `POST /api/admin/upload`, receives a URL back, appended to `form.images[]`.
- URL text input: paste a direct URL and press Enter — appended to `form.images[]`.
- Each uploaded image is shown as a 72×72 thumbnail with a remove button.

**Section: ویدیوهای محصول (Product Videos)**
- File picker (`accept="video/mp4,video/webm,video/quicktime,video/ogg"`): same upload endpoint.
- URL text input: paste a video URL and press Enter.
- Accepts: MP4, WebM, MOV, OGG. Max size: 50 MB.

**Section: اطلاعات پایه (Basic Info)**
- **نام محصول*** — text input, required. Auto-generates the slug.
- **اسلاگ*** — text (LTR direction), required. Auto-filled from name, editable.
- **توضیحات** — text input, optional.
- **وزن (گرم)** — number input (step 0.01, min 0), required at API level.
- **عیار** — number input (step 1, min 0), default 18. Free-form; not a dropdown.
- **موجودی** — number input (step 1, min 0), default 0.
- **دسته‌بندی*** — `<select>` dropdown populated from `GET /api/categories`. Required.
- **Checkboxes** (displayed inline next to the category): ویژه (featured), منتشر (published), ارسال فوری (express_shipping), کم اجرت (low_wage), جدیدترین (new_arrival).

**Section: قیمت‌گذاری و اجرت (Pricing and Wage)**
- **قیمت پایه (تومان)*** — number input (step 1000, LTR direction), required at API level. Has a "قیمت لحظه‌ای طلا" button that fills this from the live 18k gold rate × weight × (karat/18).
- **قیمت ثابت** toggle — locks this product out of live repricing.
- **اجرت اختصاصی** toggle — when on, reveals:
  - **درصد اجرت (%)** — number input (step 0.5, 0–100), optional.
  - **اجرت ثابت (ت/گرم)** — number input (step 1000), optional.
- **Price preview panel** — shows live breakdown: base price, اجرت, tax (if any), final price.

**Section: تنوع وزنی (Weight Variants, optional)**
- Repeating rows of: weight (grams), base price (toman), stock. Each row also has a "قیمت لحظه‌ای طلا" fill button. Rows with weight ≤ 0 or price ≤ 0 are stripped before submission.

**Section: مشخصات محصول (Spec Table, optional)**
- Repeating rows of: label (string), value (string). Empty rows are stripped before submission. When no specs are saved, the product page falls back to `buildDefaultSpecs()` in `product-variants.ts` which shows: بسته‌بندی, عیار طلا, وزن, جنس, رنگ طلا, دسته‌بندی, ارسال, گارانتی.

### 7. Upload endpoint

**File:** `delly-gold/src/app/api/admin/upload/route.ts`

```
POST /api/admin/upload
Content-Type: multipart/form-data
field: file
```

- Accepts images: JPEG, PNG, WebP, GIF — max 5 MB.
- Accepts videos: MP4, WebM, OGG, QuickTime — max 50 MB.
- Saves to `UPLOAD_DIR` (env var, defaults to `public/uploads/`; in Docker it is `/app/data/uploads`).
- Returns `{ success: true, data: { url: "/api/uploads/<filename>", name: "<filename>" } }`.
- Requires admin JWT **or** a valid `X-Bot-Key` header.

### 8. Pricing logic

**File:** `delly-gold/src/lib/pricing.ts`

Final price = base price + اجرت + tax.

- **Base price**: if live pricing is on (`live_pricing_enabled = "1"`) and the product does not have `fixed_price = 1`, it is recalculated on every request as `liveRate × weight × (karat/18)`. Otherwise the stored `price` is used.
- **اجرت**: `basePrice × (markupPct / 100) + fixedFeePerGram × weight`. Uses per-product values if `ajrat_override = 1`, otherwise the global settings.
- **Tax**: `ajrat × (taxPct / 100)` — only on the wage part, not on the gold value.

### 9. Access control

**File:** `delly-gold/src/lib/auth.ts`

`requireAdmin(req)` checks for a valid JWT (from `auth_token` httpOnly cookie or `Authorization: Bearer` header) and verifies the token's `role === "ADMIN"`. Both the POST and PUT product API routes call this before processing the body.

---

## Step-by-Step: How an admin adds a product

1. Log in as an admin user at `/login`.
2. Navigate to `/admin/products`.
3. Click **"افزودن محصول"** (top-right button).
4. **Upload images** (optional but recommended): click the dashed image box, select image files (JPEG/PNG/WebP/GIF, ≤ 5 MB each), or paste an image URL and press Enter.
5. **Upload videos** (optional): click the dashed video box, select a video file (MP4/WebM, ≤ 50 MB), or paste a URL.
6. Fill in **نام محصول** — the slug is auto-generated but can be edited.
7. Fill in **اسلاگ** — must be unique site-wide; lowercase latin + hyphens.
8. Fill in **توضیحات** (optional) — free-text product description.
9. Fill in **وزن (گرم)** — product weight in grams (required at API level).
10. Fill in **عیار** — gold karat purity (default 18; typical values: 18, 21, 24).
11. Fill in **موجودی** — initial stock count (default 0).
12. Select **دسته‌بندی** from the dropdown (required) — categories are managed at `/admin/categories`.
13. Toggle checkboxes as needed: ویژه, منتشر (checked by default), ارسال فوری, کم اجرت, جدیدترین.
14. Fill in **قیمت پایه (تومان)** — either type the number or click "قیمت لحظه‌ای طلا" to auto-fill from the current 18k gold rate.
15. Toggle **قیمت ثابت** if this product should not follow the live gold rate.
16. Toggle **اجرت اختصاصی** if this product needs a different wage percent or fixed fee; fill in the two sub-fields.
17. **Weight variants** (optional): click "افزودن وزن" to add rows — each row gets its own weight, base price, and stock. Use the ✨ button per row to fill price from the live rate.
18. **Spec table** (optional): click "افزودن مشخصه" to add label/value rows for the product detail page table.
19. The **price preview panel** appears once a base price > 0 is entered, showing the live breakdown.
20. Click **"ذخیره محصول"** — the form POSTs to `/api/products`. On success the modal closes and the product list refreshes.

---

## Conclusions and Recommendations

### What works well
- The form is comprehensive and covers all the pricing complexity (live gold, per-product wage override, fixed-price lock).
- The price preview in the form uses the same `calcFinalPrice` function as the storefront, so there is no discrepancy between what the admin sees and what the customer pays.
- Upload endpoint is shared for images and videos, keeps files on the same persistent volume as the database.

### Issues and recommendations

1. **`coin` checkbox missing from the form UI** — the database column `coin` exists and the API accepts it, but the admin form's checkbox list (`[{k:"featured",...},{k:"published",...},{k:"express_shipping",...},{k:"low_wage",...},{k:"new_arrival",...}]`) does not include `{k:"coin", l:"سکه و آبشده"}`. Creating a product through the UI always stores `coin = false`. The field must be added to the checkbox array in the form.

2. **Karat is a free-text number input, not a constrained dropdown** — a user can enter any integer. The system only meaningfully handles 18, 21, and 24 (the `karatLabel` helper in `product-variants.ts`). A `<select>` with options 18/21/24 would prevent bad data.

3. **Prisma schema is stale** — `delly-gold/prisma/schema.prisma` is missing `express_shipping`, `low_wage`, `coin`, `new_arrival`, `fixed_price`, `variants`, `specs`, and the `videos` column. It was superseded by the runtime `ensureSchema` migration guards in `db.ts`. If Prisma CLI is ever run against this schema it will produce a migration that drops those columns. The schema file should either be updated or removed to avoid confusion.

4. **No slug validation on the client** — the form accepts any characters in the slug field. The `autoSlug` function strips non-`a-z0-9-` characters when auto-generating from the name, but a user can then type anything manually. A client-side check matching the auto-slug regex would prevent 409 conflicts caused by slugs with Persian characters.

5. **Description is a single-line `<input>`** — the description field is `<input style={inp}...>` (a text input). For a product description a `<textarea>` would be more practical.
