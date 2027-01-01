# pyairfryer

A synchronous Python library for reading marketplace search results and product
pages with Playwright. Supported marketplaces are eBay.com, Amazon.com, AliExpress.com and Temu.com.

## Install from source

Use Python 3.12 or later. From the repository root, run

```bash
python -m pip install -e .
python -m playwright install chromium
```

## Search and inspect a product

```python
from pyairfryer import ebay

with ebay.SearchParser( "laptop" ) as search:
    results = search.parse_results()

    for item in results:
        print( item.title, item.price, item.url )

    if results:
        with ebay.ProductParser( results[ 0 ].url, page = search.page ) as product:
            print( product.parse_seller_name() )
            print( product.parse_specifics_labels() )
            print( product.parse_specifics_values() )
            print( product.parse_description() )
```

Run `python example.py` to write the first page to `output/results.csv`
and print the seller and description of the first match. The example waits
three seconds before opening the listing in the same tab.

For Amazon, import `amazon` from `pyairfryer` and use `amazon.SearchParser`
and `amazon.ProductParser` with the same arguments. To run the CSV example
for Amazon and write to `output/amazon.csv`, run

```bash
python example.py amazon
```

For AliExpress, use `from pyairfryer import aliexpress` with
`aliexpress.SearchParser("air fryer")` and `aliexpress.ProductParser(url)`.
The product parser accepts AliExpress.com links such as
`https://www.aliexpress.com/item/123.html`. Run `python example.py aliexpress`
to export the first results page to `output/aliexpress.csv` and inspect the
first product. The example reuses a local profile in `.playwright/aliexpress/`.
Product fields reflect the rendered page and may be empty for image-only
descriptions or sections that have not loaded.

For Temu, use `from pyairfryer import temu` with `temu.SearchParser` and
`temu.ProductParser`. Run `python example.py temu` to write `output/temu.csv`.
The example opens Temu's homepage and submits the search form in the same
guest tab. If a security check appears, complete it in Chromium and press
Enter in the terminal. If Temu requires sign-in, the example stops. Guest
access depends on the session. A blocked product page leaves the search
CSV intact.

Use `temu.SearchParser("laptop", via_homepage=True)` for the same form flow.
Pass an existing Playwright `page` to reuse an open Temu tab. The default
constructor opens the search URL directly. Both modes wait up to ten seconds
for page data or a redirect. To handle verification, supply a
`RetryPolicy(on_challenge=...)`. Without a callback, verification and login
redirects raise `AccessBlockedError`.

The Temu example keeps Chromium's guest profile in `.playwright/temu/`
beside `example.py`. Chromium reuses persistent cookies and local storage
across runs. Temu may still request verification or sign-in. Keep this
directory private and close the previous run before using it again.

Pass `profile_dir=".playwright/temu"` to either Temu parser to opt in.
When opening a product from a search, pass only `page=search.page`
to share the active profile. Without either argument, the parser starts
a temporary session.

### Search results

`parse_results()` takes a snapshot on first use and returns a list of immutable
`pyairfryer.SearchResult` objects. Prices retain the site's formatting.
The eBay parser checks both `.s-card` and `.s-item` layouts. It looks for a direct
item link or a numeric listing ID on the card. Incomplete cards and placeholders
are skipped. Amazon reads the current price from each search result and
builds a short `/dp/` link from the product identifier (ASIN) when available.
It falls back to a direct product link. If no complete card appears within ten seconds and the page has
no recognized empty-results message, `UnexpectedPageError` reports the number
of cards, titles, prices and item links found. The example leaves existing CSV
files untouched on an empty search or parsing error.
`parse_titles()`, `parse_prices()` and `parse_urls()` read the same snapshot,
so matching indices refer to the same item. There is no automatic pagination.

### Product details

Pass a full eBay.com `/itm/` URL to `ProductParser`. The two specifics methods
return separate lists of strings in page order. A missing seller returns an
empty string. The description comes from the seller's iframe and may raise
Playwright's `TimeoutError` if the body is unavailable after 10 seconds.

For Amazon.com, pass a full `/dp/ASIN`, `/name/dp/ASIN` or `/gp/product/ASIN`
URL. Specifics include the overview and technical tables, with identical
pairs listed once. The description falls back to feature bullets. Missing
descriptions and sellers return an empty string.

Temu accepts full Temu.com URLs ending in `-g-<id>.html` or
`/goods.html?goods_id=<id>`, including regional paths such as `/de-en/`.
Multiple values for a property are joined with commas. The description includes
only text blocks. Image-only descriptions and missing sellers return an empty string.
Missing or invalid product data raises `UnexpectedPageError`.

### Browser lifecycle and errors

Both parsers open Chromium in a visible window by default. Pass `headless=True`
for background use. Use a context manager or call `stop()` to release resources.
To reuse an existing synchronous Playwright tab, pass `page=page` to either
constructor. The parser navigates that tab and leaves it open. Close a
self-managed parser before opening another one on the same thread.

### Verification and retries

Navigation times out after 30 seconds. On an HTTP 200 browser check at
`/splashui/challenge`, the parser waits up to 15 seconds for eBay to redirect
the tab. An unresolved check stops the parser unless a manual callback is set.
HTTP 403, HTTP 429 and the eBay mitigation page immediately raise
`pyairfryer.AccessBlockedError`. The error includes any `Retry-After` value
returned with a 403 or 429. Other HTTP errors also stop navigation immediately.

For unexpected destinations, the default policy allows three attempts in
total. The delay before each retry is `delay_seconds` multiplied by the retry
number, so the default pauses are three and six seconds.
Catch `pyairfryer.UnexpectedPageError` to handle both access blocks and
unexpected destinations.

For an interactive session, provide a callback to pause before retrying.
The callback receives the current Playwright page. It runs only when a
challenge is detected and another attempt is available.

```python
from pyairfryer import RetryPolicy, ebay


def review( page ):
    print( page.title() )
    input( "Complete any verification in the browser, then press Enter to retry." )


policy = RetryPolicy( max_attempts = 2, delay_seconds = 5, on_challenge = review )
with ebay.SearchParser( "laptop", headless = False, retry = policy ) as search:
    print( search.parse_results() )
```

eBay may deny access without offering a verification step. Changes in markup
or delayed content can cause incomplete or empty results.

### Migration

Replace `from just_analyse_this_ebay.parsers import SearchParser` with
`from pyairfryer import ebay` and use `ebay.SearchParser`. The same applies
to `ProductParser`. The eBay module also exports `is_expected_search_page`,
`is_expected_product_page`, `wait_for_expected_page`, `parse_result_rows`
and `parse_urls_from_cards`. The CSV example replaces the old console script.

## Development

```bash
python -m pip install -e '.[dev]'
python -m playwright install chromium
python -m pytest
ruff check .
python -m build
```

Browser tests serve local HTML through Playwright routes. They do not contact
eBay, Amazon, AliExpress or Temu. Run `python -m pytest tests/test_parsers.py` for browser-free tests.

Each marketplace lives in its own package under `src/pyairfryer/`.
Implement `BaseSearchParser._read_results()` and the four `BaseProductParser`
methods from `_base.py`. Supply the marketplace URL and validator to the base
constructor, keep selectors in the marketplace package and expose the module
in `pyairfryer/__init__.py`. AliExpress, Ozon and Wildberries
are planned.
