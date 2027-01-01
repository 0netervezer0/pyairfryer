# SearchParser

**English** · [Русский](../ru/api/search.md)

Construction opens the search page. The first call to a `parse_*` method reads the results.

```text
ebay.SearchParser(keywords, *, headless=False, page=None, retry=RetryPolicy())
amazon.SearchParser(keywords, *, headless=False, page=None, retry=RetryPolicy())
aliexpress.SearchParser(keywords, *, headless=False, page=None, profile_dir=None, retry=RetryPolicy())
```

## Parameters and attributes

- **keywords** (`str`) — search text. The parser trims surrounding whitespace, saves the result in `search.keywords` and encodes the URL. An empty query after trimming raises `ValueError`.
- **headless**, **page**, **profile_dir** — [browser settings](browser.md). Only AliExpress supports persistent profiles.
- **retry** ([RetryPolicy](errors.md)) — rules for validating the loaded page.

Pass arguments after the asterisk by name.

## Methods

| Call | Returns | Contents |
| --- | --- | --- |
| `parse_results()` | `list[SearchResult]` | Complete records in page order |
| `parse_titles()` | `list[str]` | Product titles |
| `parse_prices()` | `list[str]` | Prices as displayed |
| `parse_urls()` | `list[str]` | Links for [ProductParser](product.md) |

The first successful read captures a snapshot, even for an empty list. Each call returns a fresh list. Editing it or reloading the tab leaves the snapshot unchanged. Create a new parser to refresh the results. A failed read leaves the snapshot unset.

```python
from pyairfryer import aliexpress

with aliexpress.SearchParser( "air fryer", headless = True ) as search:
    prices = search.parse_prices()
    rows = search.parse_results()
    assert prices == [ row.price for row in rows ]
    if rows:
        print( rows[ 0 ].url )
```

## SearchResult

`pyairfryer.SearchResult(title: str, price: str, url: str)` is a frozen, slotted dataclass. The fields hold a title, a price string including currency symbols or ranges, and an absolute link. The record constructor does not validate URLs.

## Card selection

Each record needs all three fields. A recognized empty search returns `[]`. An unreadable results page raises [UnexpectedPageError](errors.md).

- **eBay** reads `.s-card` and `.s-item`, skips placeholders and removes the trailing new-tab hint from titles. A numeric listing ID supplies the link when a direct URL is missing.
- **Amazon** reads the current price and skips struck-through prices. A valid ASIN yields a short `/dp/ASIN` URL. Otherwise the parser looks for a direct product link.
- **AliExpress** checks embedded product data first. Missing or unusable data triggers a check of rendered links. An explicitly empty embedded list returns no results. The parser keeps the first complete record for each path and normalizes links to `https://www.aliexpress.com/item/123.html` without query parameters.

eBay and Amazon poll roughly every 0.5 seconds for up to 10 seconds, returning the first batch with complete cards. Later arrivals may be absent from the snapshot. AliExpress waits up to 10 seconds for readiness during navigation.
