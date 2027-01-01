# Getting started

**English** · [Русский](ru/start.md)

## Install from source

From the repository root, create a virtual environment with Python 3.12 or later. On macOS or Linux, run these commands in the same terminal.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
python -m playwright install chromium
```

On Windows PowerShell, use `py -m venv .venv` and `.\.venv\Scripts\Activate.ps1`, then run the last two commands. Playwright needs its Chromium installation even in headless mode.

## Find the first seller

Save the following as `first_search.py` and run `python first_search.py`. Chromium opens in a visible window.

```python
from pyairfryer import ebay

with ebay.SearchParser( "mechanical keyboard" ) as search:
    results = search.parse_results()
    print( "Products found", len( results ) )

    if results:
        first = results[ 0 ]
        print( first.title, first.price, first.url )
        with ebay.ProductParser( first.url, page = search.page ) as product:
            print( product.parse_seller_name() or "Seller unavailable" )
```

The count reflects complete cards in the snapshot. The site may report more matches overall. If the results are empty, `if results` skips the product page. See [error handling](api/errors.md) if the site requests verification.

## Check the installation offline

Run this example in a Python shell to check imports and the record format without launching a browser.

```pycon
>>> from pyairfryer import SearchResult, amazon
>>> item = SearchResult("USB hub", "$19.99", "https://www.amazon.com/dp/B012345678")
>>> item.price
'$19.99'
>>> amazon.is_expected_product_page(item.url)
True
```

Next, [save the results](examples.md) or review [how the parser selects cards](api/search.md).
