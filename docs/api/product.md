# ProductParser

**English** · [Русский](../ru/api/product.md)

Construction opens a product page and stores the supplied address in `product.product_url`.

```text
ebay.ProductParser(product_url, *, headless=False, page=None, retry=RetryPolicy())
amazon.ProductParser(product_url, *, headless=False, page=None, retry=RetryPolicy())
aliexpress.ProductParser(product_url, *, headless=False, page=None, profile_dir=None, retry=RetryPolicy())
```

## Parameters

**product_url** (`str`) must be a full HTTP or HTTPS address. Use `item.url` from a [SearchResult](search.md). Invalid URLs raise `ValueError` before browser launch.

| Module | Domain with optional www | Accepted paths |
| --- | --- | --- |
| `ebay` | ebay.com | `/itm/` followed by a nonempty listing path |
| `amazon` | amazon.com | `/dp/B012345678`, `/name/dp/B012345678` or `/gp/product/B012345678` |
| `aliexpress` | aliexpress.com | `/item/123.html` with a numeric ID |

An ASIN contains ten uppercase ASCII letters or digits. AliExpress also accepts two-letter subdomains such as `de.aliexpress.com` and checks that redirects preserve the original path.

For the other parameters, see [browser management](browser.md) and [RetryPolicy](errors.md).

## Methods

| Call | Returns | Missing data |
| --- | --- | --- |
| `parse_seller_name()` | `str`, store or seller name | `""` |
| `parse_description()` | `str`, description text | `""` on Amazon and AliExpress, possible timeout on eBay |
| `parse_specifics_labels()` | `list[str]`, labels in page order | `[]` |
| `parse_specifics_values()` | `list[str]`, values in page order | `[]` |

### Marketplace details

- **eBay** reads labels and values separately. Check list lengths before pairing them. The description reader waits up to 10 seconds for the body of the `#desc_ifr` iframe and can raise `playwright.sync_api.TimeoutError`.
- **Amazon** combines overview and technical tables, including collapsed rows. It retains nonempty two-cell pairs and removes identical pairs. If the main description is empty, feature bullets appear on separate lines.
- **AliExpress** caches complete pairs on the first specifications call and trims trailing colons from labels. It scrolls the description into view. Image-only sections may yield an empty string.

## Example

```python
from pyairfryer import aliexpress

with aliexpress.SearchParser( "usb hub" ) as search:
    items = search.parse_results()
    if items:
        with aliexpress.ProductParser( items[ 0 ].url, page = search.page ) as product:
            print( product.parse_seller_name() )
            print( product.parse_description() )
            print( product.parse_specifics_labels() )
            print( product.parse_specifics_values() )
```

Read the fields before navigating the tab again. See [examples](../examples.md) to process several links.
