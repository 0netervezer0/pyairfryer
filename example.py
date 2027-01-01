"""Search eBay, Amazon, AliExpress or Temu, export results to CSV and inspect the first product."""

import argparse
import csv
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

from pyairfryer import AccessBlockedError, RetryPolicy, aliexpress, amazon, ebay, temu


def wait_for_temu_verification( page ) -> None:
    if urlparse( page.url ).path.endswith( "/login.html" ):
        raise AccessBlockedError( "Temu requires login for this session. Guest access stopped." )
    print( "Complete the security check in Chromium, then press Enter here." )
    input()


def main() -> None:
    parser = argparse.ArgumentParser( description = __doc__ )
    markets = { "aliexpress": aliexpress, "ebay": ebay, "amazon": amazon, "temu": temu }
    parser.add_argument( "marketplace", choices = markets, nargs = "?", default = "ebay" )
    name = parser.parse_args().marketplace
    marketplace = markets[ name ]
    options = {}
    search_options = {}
    if name == "aliexpress":
        search_options[ "profile_dir" ] = Path( __file__ ).resolve().parent / ".playwright" / name
    if name == "temu":
        search_options[ "via_homepage" ] = True
        search_options[ "profile_dir" ] = Path( __file__ ).resolve().parent / ".playwright" / "temu"
        if sys.stdin.isatty():
            options[ "retry" ] = RetryPolicy( on_challenge = wait_for_temu_verification )
    with marketplace.SearchParser( "laptop", **options, **search_options ) as search:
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
        with marketplace.ProductParser( results[ 0 ].url, page = search.page, **options ) as product:
            print( product.parse_seller_name() )
            print( product.parse_description() )


if __name__ == "__main__":
    try:
        main()
    except AccessBlockedError as error:
        raise SystemExit( str( error ) ) from None
