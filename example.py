"""Search eBay or Amazon, export results to CSV and inspect the first product."""

import argparse
import csv
import time
from pathlib import Path

from pyairfryer import amazon, ebay


def main() -> None:
    parser = argparse.ArgumentParser( description = __doc__ )
    parser.add_argument( "marketplace", choices = ( "ebay", "amazon" ), nargs = "?", default = "ebay" )
    marketplace = amazon if parser.parse_args().marketplace == "amazon" else ebay
    with marketplace.SearchParser( "laptop" ) as search:
        results = search.parse_results()

        if not results:
            print( "No matching items. Existing CSV left unchanged." )
            return

        filename = "amazon.csv" if marketplace is amazon else "results.csv"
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
