# API reference

**English** · [Русский](../ru/api/index.md)

Import marketplace modules from the package root. Here, `market` stands for any one of these modules.

```python
from pyairfryer import aliexpress, amazon, ebay

market = aliexpress
```

| Object | Purpose | Availability |
| --- | --- | --- |
| [market.SearchParser](search.md) | Read results or individual columns | All marketplaces |
| [market.ProductParser](product.md) | Read seller, description and specifications | All marketplaces |
| [page and stop()](browser.md) | Manage a Playwright session | Both classes |
| [market.is_expected_search_page](helpers.md) | Check a search URL and query | All marketplaces |
| [market.is_expected_product_page](helpers.md) | Check a product URL | All marketplaces |
| [market.parse_result_rows](helpers.md) | Extract title and price pairs | eBay, Amazon |
| [market.parse_urls_from_cards](helpers.md) | Extract links from complete cards | eBay, Amazon |
| [market.wait_for_expected_page](helpers.md) | Validate a loaded page with retries | eBay, Amazon |

## Package types

Import these directly from `pyairfryer`.

| Type | Purpose |
| --- | --- |
| [SearchResult](search.md) | Immutable product record |
| [RetryPolicy](errors.md) | Navigation retry settings |
| [UnexpectedPageError](errors.md) | Unexpected destination or unreadable results |
| [AccessBlockedError](errors.md) | Access denial or verification challenge |
