"""Search eBay, Amazon or AliExpress, export results to CSV and inspect the first product."""

import argparse
import csv
import time
from pathlib import Path

from pyairfryer import aliexpress, amazon, ebay


def main() -> None:
    parser = argparse.ArgumentParser( description = __doc__ )
    markets = { "aliexpress": aliexpress, "ebay": ebay, "amazon": amazon }
    parser.add_argument( "marketplace", choices = markets, nargs = "?", default = "ebay" )
    name = parser.parse_args().marketplace
    marketplace = markets[ name ]
    options = {}
    if name == "aliexpress":
        options[ "profile_dir" ] = Path( __file__ ).resolve().parent / ".playwright" / name
    with marketplace.SearchParser( "laptop", **options ) as search:
        results = search.parse_results()

        if not results:
            print( "No matching items. Existing CSV left unchanged." )
            return

        filename = "results.csv" if name == "ebay" else f"{ name }.csv"
        output = Path( "output" ) / filename
        output.parent.mkdir( exist_ok = True )
        with output.open( "w", newline = "", encoding = "utf-8" ) as file:
            writer = csv.writer( file )
            writer.writerow( [ "Title", "Price", "URL" ] )
            writer.writerows( ( item.title, item.price, item.url ) for item in results )

        print( f"Saved { len( results ) } items to { output.resolve() }" )

        # Space out the two page requests and reuse the existing session.
        time.sleep( 3 )
        with marketplace.ProductParser( results[ 0 ].url, page = search.page ) as product:
            print( product.parse_seller_name() )
            print( product.parse_description() )


if __name__ == "__main__":
    main()
