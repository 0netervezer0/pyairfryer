# Examples

**English** · [Русский](ru/examples.md)

## Export a search to CSV

Run one of these commands from the repository root.

| Command | Output file |
| --- | --- |
| `python example.py` or `python example.py ebay` | `output/results.csv` |
| `python example.py amazon` | `output/amazon.csv` |
| `python example.py aliexpress` | `output/aliexpress.csv` |

The script searches for `laptop`, creates the directory if needed and overwrites the UTF-8 CSV with columns `Title`, `Price` and `URL`. An empty search or search error leaves the previous file intact. Three seconds after writing, the script opens the first product and prints its seller and description. A failure at this stage leaves the new CSV on disk.

## Create a pandas DataFrame

Install pandas with `python -m pip install pandas`. Use `asdict` because [SearchResult](api/search.md) records have no `__dict__`.

```python
from dataclasses import asdict

import pandas as pd
from pyairfryer import amazon

with amazon.SearchParser( "usb hub", headless = True ) as search:
    rows = search.parse_results()

df = pd.DataFrame.from_records(
    [ asdict( row ) for row in rows ],
    columns = [ "title", "price", "url" ],
)
print( df.head() )
```

Explicit column names preserve the schema even for an empty search. Sorting raw prices compares strings. Before calculating a mean, select one currency and decide how to handle price ranges.

## Inspect several products

Collect the links first, then pass the same tab to each product parser. Adjust the delay to respect the marketplace's rules.

```python
import time

from pyairfryer import amazon

with amazon.SearchParser( "usb hub", headless = True ) as search:
    for item in search.parse_results()[ :3 ]:
        time.sleep( 3 )
        with amazon.ProductParser( item.url, page = search.page ) as product:
            print( item.title, product.parse_seller_name() )
            labels = product.parse_specifics_labels()
            values = product.parse_specifics_values()
            for label, value in zip( labels, values, strict = True ):
                print( label, value )
```

Keeping pairs preserves repeated labels. If the two lists differ in length, `strict = True` raises `ValueError`. Check [marketplace-specific behavior](api/product.md) and the current page before reading again.
