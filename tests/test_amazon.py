import csv
import runpy
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

from pyairfryer import AccessBlockedError, SearchResult, UnexpectedPageError, amazon


@pytest.fixture
def page():
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            yield browser.new_page( java_script_enabled = False )
        finally:
            browser.close()


def test_saved_pages( page ):
    root = Path( __file__ ).resolve().parents[ 1 ] / "pages_src"
    snapshots = [ root / f"amazon_{ name }.html" for name in ( "main", "search", "product" ) ]
    if not all( path.is_file() for path in snapshots ):
        pytest.skip( "Local Amazon HTML snapshots are not available" )

    documents = {}
    for name in ( "main", "search", "product" ):
        # Firefox saved the syntax-highlighted view-source document.
        source = ( root / f"amazon_{ name }.html" ).read_text( encoding = "utf-8" )
        documents[ name ] = page.evaluate(
            """source => new DOMParser().parseFromString(source, 'text/html')
                .querySelector('#viewsource').textContent""",
            source,
        )

    def respond( route ):
        if not route.request.is_navigation_request() or route.request.frame != page.main_frame:
            route.abort()
            return
        name = "search" if "/s?" in route.request.url else "product"
        route.fulfill(
            content_type = "text/html; charset=utf-8",
            headers = { "Content-Security-Policy": "default-src 'none'" },
            body = documents[ name ],
        )

    page.route( "**/*", respond )
    page.set_content( documents[ "main" ] )
    assert page.locator( 'form input[name="field-keywords"]' ).count()
    with amazon.SearchParser( " laptop ", page = page ) as search:
        assert page.url == "https://www.amazon.com/s?k=laptop"
        results = search.parse_results()
        assert len( results ) == 16
        assert results[ 0 ] == SearchResult(
            "Dell 15.6 Laptop, FHD, Intel Core 3 100U, 8GB RAM, Windows 11 Home",
            "$398.99", "https://www.amazon.com/dp/B0H5X2GC1Y",
        )
        with amazon.ProductParser( results[ 0 ].url, page = page ) as product:
            assert product.parse_seller_name() == "Amazon.com"
            assert product.parse_description().startswith( "Effortlessly chic." )
            pairs = list( zip(
                product.parse_specifics_labels(), product.parse_specifics_values(), strict = True
            ) )
            assert ( "Brand", "Dell" ) in pairs
            assert ( "Hard-Drive Size", "512 GB" ) in pairs
        assert search.parse_titles() == [ item.title for item in results ]
        assert search.parse_prices() == [ item.price for item in results ]
        assert search.parse_urls() == [ item.url for item in results ]
    assert not page.is_closed()


def test_cards( page ):
    html = """
    <div data-component-type="s-search-result">
      <a href="/Laptop/dp/B012345678/ref=search"><h2>First</h2></a>
      <span class="a-price a-text-price">$20</span>
      <span class="a-price"><span class="a-offscreen">$10</span>$10</span>
    </div>
    <div data-component-type="s-search-result" data-asin="B012345679">
      <h2>Unavailable</h2>
    </div>
    <div data-component-type="s-search-result" data-asin="invalid">
      <a href="https://example.com/dp/B012345679"><h2>External</h2></a>
      <span class="a-price">$40</span>
    </div>"""
    page.route( "**/*", lambda route: route.fulfill( content_type = "text/html", body = html ) )
    with amazon.SearchParser( "a & b", page = page ) as search:
        assert page.url.endswith( "?k=a+%26+b" )
        cards = page.query_selector_all( "[data-component-type]" )
        assert amazon.parse_result_rows( cards ) == [ ( "First", "$10" ), ( "External", "$40" ) ]
        assert search.parse_urls() == amazon.parse_urls_from_cards( cards ) == [
            "https://www.amazon.com/Laptop/dp/B012345678/ref=search"
        ]


def test_empty_and_unknown( page, monkeypatch ):
    monkeypatch.setattr( "pyairfryer.amazon.parsers.RESULT_TIMEOUT_SECONDS", 0 )
    page.route( "**/*", lambda route: route.fulfill( content_type = "text/html", body = "?" ) )
    with amazon.SearchParser( "missing", page = page ) as search:
        with pytest.raises( UnexpectedPageError, match = "cards=0" ):
            search.parse_results()
        page.set_content( '<div class="s-no-results">No results</div>' )
        assert search.parse_results() == []


@pytest.mark.parametrize( "html", [ "<title>Robot Check</title>", '<input id="captchacharacters">' ] )
def test_challenge( page, html ):
    page.route( "**/*", lambda route: route.fulfill( content_type = "text/html", body = html ) )
    with pytest.raises( AccessBlockedError ):
        amazon.SearchParser( "laptop", page = page )


def test_validation():
    assert amazon.is_expected_product_page( "https://amazon.com/gp/product/B012345678?x=1" )
    assert not amazon.is_expected_product_page( "https://amazon.com/dp/bad" )
    assert not amazon.is_expected_search_page( "https://amazon.com/s?k=a", "b" )
    assert not amazon.is_expected_search_page( "https://amazon.com.evil.org/s?k=a", "a" )
    with pytest.raises( ValueError ):
        amazon.SearchParser( "  " )
    with pytest.raises( ValueError ):
        amazon.ProductParser( "https://amazon.com/" )


def test_product_fallbacks( page ):
    html = """
    <table class="prodDetTable">
        <tr><th>Brand</th><td>Dell<script>ignored()</script></td></tr>
        <tr><th>Brand</th><td>Dell</td></tr>
        <tr><th>Incomplete</th></tr>
    </table>
    <div id="feature-bullets"><ul><li>Thin</li><li>Light</li></ul></div>
    <a id="sellerProfileTriggerId">Shop</a>
    """
    page.route( "**/*", lambda route: route.fulfill( content_type = "text/html", body = html ) )
    with amazon.ProductParser( "https://amazon.com/dp/B012345678", page = page ) as product:
        assert product.parse_specifics_labels() == [ "Brand" ]
        assert product.parse_specifics_values() == [ "Dell" ]
        assert product.parse_description() == "Thin\nLight"
        assert product.parse_seller_name() == "Shop"
        page.set_content( "" )
        assert product.parse_description() == product.parse_seller_name() == ""


def test_amazon_export( page, tmp_path, monkeypatch ):
    script = Path( __file__ ).resolve().parents[ 1 ] / "example.py"
    monkeypatch.chdir( tmp_path )
    monkeypatch.setattr( "sys.argv", [ str( script ), "amazon" ] )
    search_parser = amazon.SearchParser
    monkeypatch.setattr( amazon, "SearchParser", lambda query: search_parser( query, page = page ) )
    html = """
    <div data-component-type="s-search-result" data-asin="B012345678">
        <h2>Laptop, black</h2><span class="a-price">$500</span>
    </div>"""
    page.route( "**/*", lambda route: route.fulfill( content_type = "text/html", body = html ) )
    runpy.run_path( str( script ), run_name = "__main__" )
    with ( tmp_path / "output/amazon.csv" ).open( encoding = "utf-8" ) as file:
        assert list( csv.reader( file ) ) == [
            [ "Title", "Price", "URL" ],
            [ "Laptop, black", "$500", "https://www.amazon.com/dp/B012345678" ],
        ]
