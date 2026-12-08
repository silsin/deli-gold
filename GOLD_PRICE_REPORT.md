# Gold Price Fetching Architecture Report
## How Deligold Gets Prices from اتحادیه طلا و جواهر

---

## Executive Summary

The Deligold platform fetches gold and commodity prices from **three upstream sources**:

1. **اتحادیه طلا و جواهر تهران (ESTJT)** — Iran's official Gold & Jewelry Union
2. **TGJU** — طلا و ارز شبکه اطلاع‌رسانی (Iran's gold/currency news network)
3. **Akbari (دلی گلد)** — The shop's own internal trading system

The system is designed with **intelligent caching and fallback mechanisms** to ensure prices are always available, even when upstream sources are slow or unreachable.

---

## Architecture Overview

### Entry Points

**Frontend → API**: `GET /api/admin/gold-price`
- Located: `d:\deligold\delly-gold\src\app\api\admin\gold-price\route.ts`
- Returns prices for 8 tradeable symbols in a single response

**Frontend Library**: `d:\deligold\delly-gold\src\lib\trade-market.ts`
- Calls the API internally and maps raw rates to trading symbols
- Provides: `livePrices()` function used by the board, trading engine, and order book

**Background Poller**: `d:\deligold\delly-gold\src\lib\gold-price-poller.ts`
- Runs on a **5-minute interval** on the server
- Keeps the price cache warm so users get instant, fresh data
- Started automatically on app boot in `src/instrumentation.ts`

---

## Price Sources & Fetching Methods

### 1. ESTJT (اتحادیه طلا و جواهر) — Primary Union Source

**URL**: `https://www.estjt.ir/tv/` (board) and `https://www.estjt.ir/price/` (fallback table)

**Data Format**: HTML table parsing

**Fetching Strategy**:
- First attempts **`/tv/` (live board)** — the official canonical rates with a timestamp
- Uses `data-field` attributes to extract standardized rate keys
- Falls back to **`/price/` table** if the board is unreachable
- Implements intelligent retry: 2 attempts with 400ms breathing room between them

**Timeout Management**:
- Board request: **75 seconds** (generous cap because union servers are slow)
- Price table: Whatever budget remains (maximum 75s total)
- Rationale: Union frequently takes 1.5–40s per request; timeout too short → frozen prices

**Rate Keys Extracted**:
| Union Data-Field | Rate Key | Item | Unit |
|---|---|---|---|
| `IRG18` | `gold18k` | طلای ۱۸ عیار | Toman/gram |
| `IRG24` | `gold24k` | طلای ۲۴ عیار | Toman/gram |
| `IRG17` | `mazanehTehran` | مظنه تهران | Toman/مثقال |
| `GOLD` | `ounceDollar` | Ounce (Dollar) | USD |
| `IRCOLD` | `coinOld` | سکه طرح قدیم | Toman/piece |
| `IRCNEW` | `coinNew` | سکه امامی | Toman/piece |
| `IRC2` | `coinHalf` | نیم سکه | Toman/piece |
| `IRC4` | `coinQuarter` | ربع سکه | Toman/piece |
| `IRCGRAM` | `coinGram` | سکه گرمی | Toman/piece |

**Parsing Logic**:
- Converts Persian numerals (۰-۹) and Arabic numerals (٠-٩) to ASCII (0-9)
- Handles decimal separators correctly (۫ = thousands separator in prices; ٫ = decimal in percentages)
- Extracts yesterday's average and daily high/low
- Calculates price deltas (amount and percentage)

**Union Timestamp**: Extracts `id="tt-price-date"` to show the official update time on the board.

---

### 2. TGJU (شبکه اطلاع‌رسانی طلا و ارز) — Gap-Fill Secondary Source

**URL**: `https://api.tgju.org/v1/market/indicator/summary-table-data/{slug}`

**Data Format**: JSON REST API

**Fetching Strategy**:
- Fetches 8 indicators in parallel batches of 3 (rate-limiter friendly)
- 200ms pause between batches to avoid burst throttling
- Each indicator retried once if it fails
- Fallback to **in-memory memo** (last known value per indicator) when fetch fails

**Rate Mapping**:
| TGJU Slug | Rate Key | Conversion |
|---|---|---|
| `geram18` | `gold18k` | Rial → Toman (÷10) |
| `geram24` | `gold24k` | Rial → Toman (÷10) |
| `ons` | `ounceDollar` | Already in USD |
| `sekee` | `coinNew` | Rial → Toman (÷10) |
| `sekeb` | `coinOld` | Rial → Toman (÷10) |
| `nim` | `coinHalf` | Rial → Toman (÷10) |
| `rob` | `coinQuarter` | Rial → Toman (÷10) |
| `gerami` | `coinGram` | Rial → Toman (÷10) |

**Resilience**:
- If a single indicator fails, uses the last known value from memory
- Tracks which rates are stale (`staleRates` array)
- Reports stale rates in the response but still returns a complete payload

**Per-Indicator Budget**: 2.5 seconds with automatic abort on timeout

---

### 3. Akbari (دلی گلد) — Internal Shop System

**URL**: `https://akbarigold.ir/server/api/prices/list.php` (POST, form-encoded)

**Data Format**: JSON response with array of price items

**Authentication**: Uses credentials stored in settings:
- `akbari_uid` — user ID
- `akbari_token` — API token

**Data Extraction**:
- Filters items by `type=1` (gold per مثقال) and `type=2` (coins per piece)
- Selects primary gold row by: active + ayar=750 (pure), falling back to active any-ayar, then inactive
- Maps coins by name matching (fuzzy, with fallbacks for minor spelling variations)

**Unit Conversions**:
- Gold: Rial per مثقال → Toman per gram
- Coins: Rial per piece → Toman per piece
- Formula: `Toman/gram = (Rial/mesghal) ÷ 10 ÷ 4.608 × (ayar/750)`

**Admin Gaps** (optional adjustments in Admin → تنظیمات):
- `akbari_gap_percent` — scales the mesghal quote (e.g., +8.3%)
- `akbari_gap_toman` — Toman/gram offset, propagated to 18k, 24k, and مظنه consistently

**Per-Side Quotes**:
- `buys` (خرید) = base + profit + masterProfit — what the shop pays customers
- `sells` (فروشی) = base − profit − masterProfit — what customers pay the shop
- Margins are per-item and converted using the same unit math as base rates

**Raw Pass-Through**:
- When Akbari is active source, the board renders the full item list 1:1 (same names, same Rial prices)
- Includes: `id`, `name`, `type`, `ayar`, `price` (Rial), `rate`, `itemWeight`, `isActive`, `allowBuy`, `allowSell`, `profit`, `masterProfit`, `sortId`, `lastUpdateTime`

---

## Caching & TTL Strategy

### In-Memory Cache

**TTL**: 60 seconds per source choice (`"auto"`, `"estjt"`, `"tgju"`, `"akbari"`)

**Cache Keys**: One entry per source in the `caches` object

**Reuse Condition**:
- Same source choice → same user request → return cached data immediately
- Different source → new request to upstream even if cache exists

### Stale Hold

**Duration**: 3 minutes after a partially-cached response

**Purpose**: Prevents hammering an upstream that just returned partial data

**Trigger**: When a source is slow or returns incomplete rates, the system marks it with `holdUntil` so immediate re-polls are blocked.

### TGJU In-Memory Memo

**Persistence**: Durable across polling cycles (stored in `tgjuMemo`)

**Usage**: When TGJU is unreachable, every rate that failed is filled with its last known value from memory

**Result**: A complete, non-empty board even during TGJU outages

---

## Source Selection & Fallback Chain

### Auto Mode (Default)

**Behavior**: `"auto"` honors the site-wide `gold_price_source` setting

**Strategy**:
1. Try **ESTJT** first (the official union → customers trust it most)
2. If ESTJT returns partial data, **gap-fill from TGJU**
3. If both fail or are too slow, fall back to **Akbari**
4. If all fail, return the last known snapshot from the DB

### Explicit Source Choice

| Choice | Source |
|---|---|
| `"estjt"` | Union board only |
| `"tgju"` | TGJU only |
| `"akbari"` | Internal shop system only |
| `"auto"` | Union → TGJU gap-fill → Akbari fallback |

### Fallback Snapshot

- Stored in the database (settings table)
- Ensures old prices always beat missing prices
- Loaded on every request; updated whenever a fresh source succeeds

---

## API Response Format

```typescript
{
  data: {
    source: "estjt" | "tgju" | "akbari" | "fallback";
    sourceTitle: "اتحادیه طلا و جواهر تهران (estjt.ir)"; // Localized
    price: 12345600;  // 18k Toman/gram
    history: [12345600];
    dates: ["1403/07/26"];
    open: 12300000;
    high: 12400000;
    low: 12200000;
    changeAmount: 45600;  // Toman
    changePercent: "0.37"; // %
    isUp: true;
    updatedAt: 1729152456123;  // Milliseconds
    rates: {
      gold18k: 12345600,
      gold24k: 16460800,
      mazanehTehran: 2835000,
      ounceDollar: 2850,
      coinNew: 14750000,
      coinOld: 15000000,
      coinHalf: 7500000,
      coinQuarter: 3750000,
      coinGram: 185000
    };
    changes: {
      gold18k: { amount: 45600, percent: 0.37, isUp: true },
      // ... other rates
    };
    buys?: {  // Only when source carries margins (akbari)
      gold18k: 12400000,
      // ... only rates where the shop sets margins
    };
    sells?: {
      gold18k: 12300000,
      // ...
    };
    cached?: boolean;
    stale?: boolean;
    fallback?: boolean;
    staleRates?: ["coinHalf", "coinQuarter"];  // TGJU indicators that missed
    note?: "مهلت درخواست تمام شد؛ دوباره تلاش کنید.";  // Why fallback/stale
    unionUpdatedAt?: "۱۴۰۳/۰۷/۲۶ - ۱۵:۴۵";  // Union's own timestamp
    akbariItems?: [/* raw shop item list */];  // Only when source="akbari"
  }
}
```

---

## Background Polling Behavior

### Poller Loop (Every 5 Minutes)

1. **Boot Delay**: 2 seconds after app start (allows services to initialize)
2. **Interval**: 5 minutes (300 seconds)
3. **Request**: `GET /api/admin/gold-price?source={choice}&refresh=1`
4. **Execution**: Uses the same API route as manual refreshes
5. **Cache Effect**: Shared cache means poller and user refreshes see identical data

### Logging

```
[gold-price] starting — every 300s, source=auto
[gold-price] updated from estjt · 18k=12345600 · 1243ms
[gold-price] upstream did not answer this cycle (75012ms) — keeping last known rates
[gold-price] cycle failed: ECONNREFUSED
```

### Purpose

- Eliminates the "cold start" problem (first user must wait 75s for union)
- Ensures `3:00 AM with zero traffic` still has fresh prices
- Keeps the database snapshot up-to-date

---

## Trade Symbols & Symbol Mapping

**Tradeable Symbols** (8 total):

| Symbol | Name | Unit | Kind | Source |
|---|---|---|---|---|
| `GOLD18` | طلای ۱۸ عیار | گرم | gold | rates.gold18k |
| `GOLD24` | طلای ۲۴ عیار | گرم | gold | rates.gold24k |
| `MAZANEH` | مظنه تهران | مثقال | gold | rates.mazanehTehran |
| `COIN_NEW` | سکه امامی (طرح جدید) | عدد | coin | rates.coinNew |
| `COIN_OLD` | سکه بهار آزادی (طرح قدیم) | عدد | coin | rates.coinOld |
| `COIN_HALF` | نیم سکه | عدد | coin | rates.coinHalf |
| `COIN_QUARTER` | ربع سکه | عدد | coin | rates.coinQuarter |
| `COIN_GRAM` | سکه گرمی | عدد | coin | rates.coinGram |

**Mapping Logic** (`livePrices()` function):
- Fetches raw `GoldMarketData` from the API
- Maps each `rates` field to its symbol
- Validates: must be a finite positive number
- Rounds to integer (Toman)
- Skips missing or invalid rates (partial sources are OK)

**Side Quotes** (buy/sell margins):
- Only included if the base rate exists for that symbol
- Buy ≥ Sell validation (prevents reversed quotes)
- Akbari-specific: shop's per-item margin applied

---

## Error Handling & Resilience

### Network Failures

| Layer | Handling |
|---|---|
| Union (ESTJT) | Retry once + fallback to price table |
| TGJU | Retry once per indicator + in-memory memo fallback |
| Akbari | Check credentials first; skip if not configured |

### Timeouts

| Source | Timeout | Rationale |
|---|---|---|
| ESTJT board | 75s | Union is genuinely slow; longer cap means real answers vs. frozen prices |
| ESTJT price table | Remaining budget | Fast backup |
| TGJU per-indicator | 2.5s | Network timeout, not waiting for slow origins |
| Akbari | Deadline remaining | Respects parent request budget |

### Partial Data

- TGJU uses last-known values (memo) for any missing indicators
- Akbari may match zero coins → rates incomplete but gold is always present
- Response flags `partial: true` to signal gaps
- Stale data is marked `stale: true` with explanation in `note`

### Credentials

- Akbari requires `akbari_uid` and `akbari_token` in Admin settings
- Missing credentials → skip Akbari, fall through to TGJU/ESTJT
- Stored in the settings table (Admin UI)

---

## Performance Metrics

### Typical Response Times

- **ESTJT board**: 1.5–40s (union rate limit)
- **TGJU (3 indicators)**: 300–600ms per batch
- **Akbari**: 200–800ms
- **Cache hit**: <5ms
- **API route total**: <100ms with cache; 2–45s without

### Budget Management

- Background poller: Unlimited (runs on schedule, not user-facing)
- User-facing route: Serverless deadline (300s typical max)
- Each source gets a slice of the budget so one slow origin doesn't starve others

---

## Data Accuracy & Conversion

### Unit Conversions

| Item | Source Unit | App Unit | Formula |
|---|---|---|---|
| 18k Gold | Rial/مثقال (ESTJT) | Toman/gram | ÷ 10 ÷ 4.608 × (ayar/750) |
| Coins | Rial/piece (TGJU) | Toman/piece | ÷ 10 |
| Ounce | USD (ESTJT/TGJU) | USD | Direct (no conversion) |
| Akbari Gold | Rial/مثقال | Toman/gram | Same formula + admin gap |

### Numeral Conversion

- Persian: ۰–۹ → 0–9
- Arabic: ٠–٩ → 0–9
- Decimal separators normalized (۫ thousands, ٫ decimal in percentages)

### Rounding

- All final prices rounded to nearest Toman (integer)
- Deltas and percentages computed before rounding
- Precision: ±1 Toman due to rounding

---

## Configuration & Admin Settings

### Settings Table Keys

| Key | Type | Example | Purpose |
|---|---|---|---|
| `gold_price_source` | string | `"auto"` | Which source to use |
| `akbari_uid` | string | `"user123"` | Akbari API user ID |
| `akbari_token` | string | `"token..."` | Akbari API token |
| `akbari_gap_percent` | float | `"8.3"` | % markup on Akbari gold |
| `akbari_gap_toman` | float | `"500"` | ±Toman/gram adjustment |

### UI Location

- Admin → تنظیمات → قیمت‌گذاری (Pricing tab)
- Choose source, enter Akbari credentials, set margins

---

## Testing & Debugging

### Query Parameters

```
GET /api/admin/gold-price?source=auto        # Use setting
GET /api/admin/gold-price?source=estjt       # Force union
GET /api/admin/gold-price?source=tgju        # Force TGJU
GET /api/admin/gold-price?source=akbari      # Force shop system
GET /api/admin/gold-price?refresh=1          # Skip cache (poller only)
```

### Logs

- All sources logged to server console with timing and result code
- Stale/fallback reasons printed to stdout and included in response
- Akbari diagnostics (missing credentials, network errors) captured in `akbariDiag`

### Live Price Monitoring

- Check Admin → تنظیمات → قیمت‌گذاری for current source and rates
- Board footer shows `source`, `updatedAt`, and any warnings
- `staleRates` array lists which indicators failed (TGJU)

---

## Summary: Price Flow Diagram

```
[User/Poller]
    ↓
[GET /api/admin/gold-price?source={choice}]
    ↓
[livePrices() in trade-market.ts]
    ↓
[API Route Handler]
    ├─→ Check cache (60s TTL) → return if hit
    ├─→ Determine source (auto/estjt/tgju/akbari)
    │
    ├─ If ESTJT:
    │   ├─→ Fetch estjt.ir/tv (75s timeout)
    │   └─→ Parse HTML, extract rates, add timestamp
    │
    ├─ If TGJU:
    │   ├─→ Fetch 8 indicators in batches (2.5s each)
    │   └─→ Use in-memory memo for failures
    │
    ├─ If Akbari:
    │   ├─→ Check credentials
    │   ├─→ POST to akbarigold.ir
    │   ├─→ Parse item list, apply margins
    │   └─→ Return per-side quotes
    │
    ├─ If all fail:
    │   └─→ Return last snapshot from DB
    │
    ├─→ Validate rates (positive, finite)
    ├─→ Cache result (60s)
    ├─→ Store snapshot in DB
    └─→ Return response
```

---

## Conclusion

Deligold's price-fetching system is **resilient, multi-sourced, and user-facing fast** through:

1. **Three independent upstream sources** ensure data is available even if one fails
2. **Intelligent caching** (60s TTL + DB snapshot) keeps response times under 100ms
3. **Background polling** (every 5 minutes) eliminates cold starts
4. **Generous timeouts** (75s for union) prioritize data accuracy over low latency for user requests
5. **Per-side quotes** (Akbari) support dynamic margin models
6. **Admin controls** (source choice, gap adjustments) allow operators to tune behavior
7. **Detailed logging & diagnostics** make debugging upstream issues straightforward

The system prioritizes correctness (customers see what the union publishes) and reliability (prices never go missing), while keeping user-facing latency minimal through pre-warming and fallback mechanisms.
