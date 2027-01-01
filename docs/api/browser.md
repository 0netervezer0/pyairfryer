# Browser management

**English** · [Русский](../ru/api/browser.md)

Both classes use synchronous Playwright. Construction immediately navigates to the requested URL. The `parser.page` attribute holds the active `playwright.sync_api.Page`.

| Parameter | Type and default | Behavior |
| --- | --- | --- |
| `headless` | `bool = False` | Set to `True` to launch Chromium without a window |
| `page` | `Page \| None = None` | The parser navigates the supplied tab and leaves it open. Its owner controls window visibility |
| `profile_dir` | `str \| Path \| None = None` | AliExpress only. Directory for a persistent Chromium profile |

## Release resources

`stop() -> None` releases resources created by the parser. Calling it again is safe. A `with` block calls it automatically, even on exceptions. On the same thread, close a self-managed session before launching another or share an open tab.

```python
from pyairfryer import ebay

search = ebay.SearchParser( "usb hub", headless = True )
try:
    items = search.parse_results()
finally:
    search.stop()
```

## Persistent AliExpress profile

Sessions are temporary by default. With `profile_dir`, the parser creates the directory if needed. Cookies and local storage can persist across runs. Keep the directory private and avoid opening the same profile in two processes at once.

```python
from pyairfryer import aliexpress

with aliexpress.SearchParser(
    "air fryer", profile_dir = ".playwright/aliexpress"
) as search:
    rows = search.parse_results()
    if rows:
        with aliexpress.ProductParser( rows[ 0 ].url, page = search.page ) as product:
            print( product.parse_seller_name() )
```

Passing both `page` and `profile_dir` raises `ValueError`. The tab already belongs to a profile. After the inner parser closes, the tab still shows the product. The saved [search snapshot](search.md) remains available.

The `python example.py aliexpress` command uses `.playwright/aliexpress` beside `example.py`. Relative paths in your own code resolve from the working directory.
