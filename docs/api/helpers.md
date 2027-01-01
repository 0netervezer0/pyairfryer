# Helper functions

**English** · [Русский](../ru/api/helpers.md)

## URL validation

All three modules export two functions that check strings without network requests. The optional page title helps detect verification pages. A return value of `True` does not guarantee that the browser has loaded product data.

```text
is_expected_search_page(url: str, keywords: str, page_title: str | None = None) -> bool
is_expected_product_page(url: str, page_title: str | None = None) -> bool
```

The first function checks the URL against the original query text. The second checks the [product URL format](product.md).

| Module | Example search path for `air fryer` |
| --- | --- |
| `ebay` | `/sch/i.html?_nkw=air+fryer` |
| `amazon` | `/s?k=air+fryer` |
| `aliexpress` | `/wholesale?SearchText=air+fryer` or `/w/wholesale-air-fryer.html` |

```pycon
>>> from pyairfryer import aliexpress, ebay
>>> aliexpress.is_expected_search_page("https://de.aliexpress.com/w/wholesale-air-fryer.html", "Air fryer")
True
>>> ebay.is_expected_product_page("https://www.ebay.com/itm/123", "Robot Check")
False
```

## Read individual cards

**eBay** and **Amazon** only. The `cards` parameter accepts an iterable of `playwright.sync_api.ElementHandle` objects. These functions read the supplied elements immediately.

```text
ebay.parse_result_rows(cards, blocked_markers=("Shop on eBay", "to")) -> list[tuple[str, str]]
amazon.parse_result_rows(cards, blocked_markers=()) -> list[tuple[str, str]]
ebay.parse_urls_from_cards(cards) -> list[str]
amazon.parse_urls_from_cards(cards) -> list[str]
```

`parse_result_rows` returns title and price pairs even if the link is missing. It skips pairs where either field is empty or exactly matches an entry in `blocked_markers`. Passing a tuple replaces the defaults.

`parse_urls_from_cards` returns links only for complete cards with the default filters. The two lists may differ in length. Use [SearchParser.parse_results()](search.md) to keep fields aligned.

```python
from pyairfryer import amazon

with amazon.SearchParser( "usb hub" ) as search:
    search.parse_results()
    cards = search.page.query_selector_all( '[data-component-type="s-search-result"]' )
    print( amazon.parse_result_rows( cards ) )
    print( amazon.parse_urls_from_cards( cards ) )
```

## wait_for_expected_page

**eBay** and **Amazon** only. Validates an already loaded page and returns `None` on success.

```text
wait_for_expected_page(probe, reload_page, expected_url, keywords, *,
                       page_validator=None, page_description="search page",
                       max_attempts=3, retry_delay_seconds=3.0) -> None
```

- `probe()` returns a pair of strings `(url, title)` on each check.
- `reload_page(expected_url)` opens the target before the next attempt.
- `keywords` supplies the default search check. A custom `page_validator(url, title)` overrides that check. For a product, pass `is_expected_product_page` and an empty query string.
- `page_description` names the page in error messages.
- `max_attempts` and `retry_delay_seconds` follow the [retry rules](errors.md). The last unsuccessful check raises `UnexpectedPageError`.

This browser-free example simulates one redirect from the homepage to search results.

```python
from pyairfryer import ebay

history = [ "https://www.ebay.com/" ]
target = "https://www.ebay.com/sch/i.html?_nkw=laptop"
ebay.wait_for_expected_page(
    lambda: ( history[ -1 ], "eBay" ),
    history.append,
    target,
    "laptop",
    retry_delay_seconds = 0,
)
assert history[ -1 ] == target
```
