# pyairfryer

**English** · [Русский](ru/index.md)

Search **eBay.com**, **Amazon.com** and **AliExpress.com** with synchronous Playwright in Python 3.12 or later. Version 0.1.0 reads one page of results per search. It does not follow pagination links.

```python
from pyairfryer import amazon

with amazon.SearchParser( "usb hub", headless = True ) as search:
    for item in search.parse_results()[ :5 ]:
        print( item.price, item.title )
```

## Find your starting point

| Task | Guide |
| --- | --- |
| Install Chromium and run a search | [Getting started](start.md) |
| Export CSV, create a DataFrame or inspect several products | [Examples](examples.md) |
| Look up a signature, return type or exception | [API reference](api/index.md) |
| Diagnose missing results | [Troubleshooting](api/errors.md) |

## How a search works

1. [SearchParser](api/search.md) opens a results page. The first call to any reading method captures titles, prices and links together.
2. [ProductParser](api/product.md) opens a link from that snapshot and reads the seller, specifications and description.
3. Both parsers can [share a tab](api/browser.md). Capture the results before navigating to a product.

To switch marketplaces, replace `amazon` with `ebay` or `aliexpress` and use links from the corresponding site. Page language, availability and layout changes can affect results.
