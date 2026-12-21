"""Search eBay, export results to CSV and inspect the first product."""

import csv
from pathlib import Path

from pyairfryer import ebay


def main() -> None:
    with ebay.SearchParser( "laptop" ) as search:
        results = search.parse_results()

    output = Path( "output/results.csv" )
    output.parent.mkdir( exist_ok = True )
    with output.open( "w", newline = "", encoding = "utf-8" ) as file:
        writer = csv.writer( file )
        writer.writerow( [ "Title", "Price", "URL" ] )
        writer.writerows( ( item.title, item.price, item.url ) for item in results )

    # Only fetch a description if the search returned at least one product.
    if results:
        with ebay.ProductParser( results[ 0 ].url ) as product:
            print( product.parse_seller_name() )
            print( product.parse_description() )


if __name__ == "__main__":
    main()
