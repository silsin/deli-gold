# Review: Hierarchical Category Navigation

## Commit
`d5b7270` — feat: hierarchical category navigation in post-creation flow

## Verification evidence (from commit message)
`py -m py_compile handlers/post_creator.py` → exit 0 (syntax-only check only).

---

## Blocker

### `fetch_categories` strips `parent_id` and `child_count` before returning

**File:** `telegram-bot/handlers/website_publisher.py`, lines 42–46

`fetch_categories` builds its return list with an explicit field-whitelist:

```python
return [
    {"id": str(row.get("id", "")), "name": str(row.get("name", ""))}
    for row in rows
    if row.get("id") and row.get("name")
]
```

Only `id` and `name` survive. `parent_id` and `child_count` are dropped unconditionally, regardless of what the API returns.

**Impact on `_ask_category`** (`post_creator.py` lines 456–469):

- `top_level` filter — `cat.get("parent_id")` is always `None` (key absent) → evaluates falsy → **every category passes as top-level**, including children. No hierarchical separation occurs.
- `child_count` guard — `cat.get("child_count", 0)` is always `0` → **every category gets `CB_CATEGORY_PREFIX`**, never `CB_CAT_NAV_PREFIX`. No parent navigation button is ever rendered.

**Impact on `cat_nav_callback`** (`post_creator.py` lines 484–526):

- The children filter `str(cat.get("parent_id", "")) == str(parent_id)` can never match because `parent_id` is never in any dict. Any path that somehow reached this callback would display an empty children list (only Back and Skip buttons).

**Net user-visible consequence:** The UI degrades silently to the old flat list (all categories at once, all as direct-select buttons). No navigation drill-down is possible. The feature as specified — "press دسته دوم, then see its children" — is never reachable at runtime.

**Required correction:** Extend `fetch_categories` to pass through `parent_id` and `child_count` (or equivalent) from the raw API row:

```python
return [
    {
        "id": str(row.get("id", "")),
        "name": str(row.get("name", "")),
        "parent_id": row.get("parent_id"),          # None for top-level
        "child_count": int(row.get("child_count") or 0),
    }
    for row in rows
    if row.get("id") and row.get("name")
]
```

No other change is required to `post_creator.py`; its logic is correct once the data is present.
