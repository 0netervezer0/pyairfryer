import csv
import runpy
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

from pyairfryer import (
    AccessBlockedError,
    RetryPolicy,
    SearchResult,
    UnexpectedPageError,
    ebay,
)


@pytest.fixture
def page():
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        try:
            yield page
        finally:
            browser.close()


def test_search_snapshot( page ):
    def card( title, price, link ):
        return f"""<div class="s-card">
          <span class="s-card__title">{ title }</span>
          <span class="s-card__price">{ price }</span>
          <a class="s-card__link" href="{ link }"></a>
        </div>"""

    html = (
        card( "Alpha", "$10", "/itm/1" )
        + card( "No link", "$20", "" )
        + card( "Shop on eBay", "$30", "/itm/3" )
        + card( "Invalid", "to", "/itm/4" )
        + card( "Beta Opens in a new window or tab", "$40", "https://www.ebay.com/itm/5" )
    )
    page.route( "**/*", lambda route: route.fulfill( content_type = "text/html", body = html ) )
    with ebay.SearchParser( "a & b", page = page ) as search:
        assert page.url.endswith( "?_nkw=a+%26+b" )
        assert search.parse_results() == [
            SearchResult( "Alpha", "$10", "https://www.ebay.com/itm/1" ),
            SearchResult( "Beta", "$40", "https://www.ebay.com/itm/5" ),
        ]
        # Clear the page to verify that subsequent calls use the cached results.
        page.set_content( "" )
        assert search.parse_titles() == [ "Alpha", "Beta" ]
        assert search.parse_prices() == [ "$10", "$40" ]
        assert search.parse_urls() == [
            "https://www.ebay.com/itm/1",
            "https://www.ebay.com/itm/5",
        ]
    assert not page.is_closed()


def test_product( page ):
    html = """
    <div class="ux-layout-section-evo__item--description-list">
      <span class="ux-labels-values__labels">Brand</span>
      <span class="ux-labels-values__values">Example</span>
    </div>
    <div class="x-store-information__header"><b class="ux-textspans--BOLD">Shop</b></div>
    <iframe id="desc_ifr" srcdoc="<body>Item description</body>"></iframe>
    """
    page.route( "**/*", lambda route: route.fulfill( content_type = "text/html", body = html ) )
    with ebay.ProductParser( "https://www.ebay.com/itm/1", page = page ) as product:
        assert product.parse_specifics_labels() == [ "Brand" ]
        assert product.parse_specifics_values() == [ "Example" ]
        assert product.parse_seller_name() == "Shop"
        assert product.parse_description() == "Item description"
        page.set_content( "" )
        assert product.parse_seller_name() == ""


def test_owned_browser_cleanup( monkeypatch ):
    def navigate( self, url ):
        self.page.route(
            "**/*",
            lambda route: route.fulfill(
                content_type = "text/html", body = '<div class="srp-save-null-search">No results</div>'
            ),
        )
        self.page.goto( url )

    monkeypatch.setattr( ebay.SearchParser, "_navigate", navigate )
    with ebay.SearchParser( "empty", headless = True ) as parser:
        assert parser.parse_results() == []
    parser.stop()
    assert parser.page.is_closed()


def test_http_error( page ):
    page.route( "**/*", lambda route: route.fulfill( status = 503, body = "Unavailable" ) )
    with pytest.raises( UnexpectedPageError, match = "HTTP 503" ):
        ebay.SearchParser( "laptop", page = page )
    assert not page.is_closed()


def test_challenge_recovery( page ):
    requests = []
    challenges = []

    def respond( route ):
        requests.append( route.request.url )
        if len( requests ) == 1:
            title = "Pardon Our Interruption"
            route.fulfill(
                content_type = "text/html", body = f"<title>{ title }</title>"
            )
        else:
            route.fulfill( content_type = "text/html", body = "<title>Item</title>" )

    page.route( "**/*", respond )
    retry = RetryPolicy( max_attempts = 2, delay_seconds = 0, on_challenge = challenges.append )
    url = "https://www.ebay.com/itm/1"
    with ebay.ProductParser( url, page = page, retry = retry ):
        assert page.title() == "Item"
    assert requests == [ url, url ]
    assert challenges == [ page ]


@pytest.mark.parametrize( "status", [ 403, 429 ] )
@pytest.mark.parametrize( "headers", [ {}, { "Retry-After": "60" } ] )
def test_denial_stops_navigation( page, status, headers ):
    requests = []
    challenges = []

    def respond( route ):
        requests.append( route.request.url )
        route.fulfill( status = status, headers = headers, body = "Denied" )

    page.route( "**/*", respond )
    policy = RetryPolicy( delay_seconds = 0, on_challenge = challenges.append )
    with pytest.raises( AccessBlockedError, match = f"HTTP { status }" ) as error:
        ebay.SearchParser( "laptop", page = page, retry = policy )
    if headers:
        assert "Retry-After: 60" in str( error.value )
    assert requests == [ "https://www.ebay.com/sch/i.html?_nkw=laptop" ]
    assert challenges == []


def test_unresolved_check_is_not_reloaded( page ):
    requests = []

    def respond( route ):
        requests.append( route.request.url )
        route.fulfill( content_type = "text/html", body = "<title>Browser Check</title>" )

    page.route( "**/*", respond )
    with pytest.raises( AccessBlockedError ):
        ebay.SearchParser( "laptop", page = page, retry = RetryPolicy( delay_seconds = 0 ) )
    assert len( requests ) == 1


@pytest.mark.parametrize( "status", [ 200, 403 ] )
def test_browser_check_redirect( page, status, monkeypatch ):
    url = "https://www.ebay.com/sch/i.html?_nkw=laptop"
    check = "https://www.ebay.com/splashui/challenge"
    requests = []

    def respond( route ):
        requests.append( route.request.url )
        if route.request.url == check:
            # Let the site finish its own navigation without a parser retry.
            route.fulfill(
                content_type = "text/html",
                body = f"""<title>Checking your browser</title>
                    <script>setTimeout(() => location.replace('{ url }'), 100)</script>""",
            )
        else:
            route.fulfill( status = status, content_type = "text/html", body = "<title>Results</title>" )

    # Start on the check page directly so no HTTP redirect leaves the local routes.
    goto = page.goto
    monkeypatch.setattr( page, "goto", lambda target, **kwargs: goto( check, **kwargs ) )
    page.route( "**/*", respond )
    retry = RetryPolicy( max_attempts = 1 )
    if status == 403:
        with pytest.raises( AccessBlockedError, match = "HTTP 403" ):
            ebay.SearchParser( "laptop", page = page, retry = retry )
    else:
        with ebay.SearchParser( "laptop", page = page, retry = retry ):
            assert page.title() == "Results"

    assert requests == [ check, url ]


def test_unrecognized_results_can_be_read_again( page, monkeypatch ):
    monkeypatch.setattr( "pyairfryer.ebay.parsers.RESULT_TIMEOUT_SECONDS", 0 )
    html = '<div class="s-card"><span class="s-card__title">Laptop</span></div>'
    page.route( "**/*", lambda route: route.fulfill( content_type = "text/html", body = html ) )
    with ebay.SearchParser( "laptop", page = page ) as search:
        with pytest.raises( UnexpectedPageError, match = "cards=1, titles=1, prices=0" ):
            search.parse_results()

        page.set_content( """
            <div class="s-card" data-listingid="123456789012">
                <span class="s-card__title">Laptop</span>
                <span class="s-card__price">$300</span>
            </div>
        """ )
        assert search.parse_urls() == [ "https://www.ebay.com/itm/123456789012" ]


def test_example_exports_delayed_cards( page, tmp_path, monkeypatch ):
    script = Path( __file__ ).resolve().parents[ 1 ] / "example.py"
    monkeypatch.chdir( tmp_path )
    monkeypatch.setattr( "sys.argv", [ str( script ) ] )
    search_parser = ebay.SearchParser
    monkeypatch.setattr( ebay, "SearchParser", lambda query: search_parser( query, page = page ) )
    html = """
        <div class="s-card"><span class="s-card__title">Shop on eBay</span></div>
        <script>
            setTimeout(() => document.body.insertAdjacentHTML("beforeend", `
                <div class="s-card">
                    <a class="s-card__link" href="/help">Help</a>
                    <a href="/itm/123"><span class="s-card__title">Laptop, silver</span></a>
                    <span class="s-card__price">$200</span>
                </div>
                <div class="s-item">
                    <a class="s-item__link" href="/itm/456"><h3 class="s-item__title">Laptop</h3></a>
                    <span class="s-item__price">$300</span>
                </div>
            `), 150)
        </script>
    """

    def respond( route ):
        body = html if "/sch/" in route.request.url else '<iframe id="desc_ifr" srcdoc="Details"></iframe>'
        route.fulfill( content_type = "text/html", body = body )

    page.route( "**/*", respond )
    runpy.run_path( str( script ), run_name = "__main__" )
    output = tmp_path / "output" / "results.csv"
    with output.open( newline = "", encoding = "utf-8" ) as file:
        assert list( csv.reader( file ) ) == [
            [ "Title", "Price", "URL" ],
            [ "Laptop, silver", "$200", "https://www.ebay.com/itm/123" ],
            [ "Laptop", "$300", "https://www.ebay.com/itm/456" ],
        ]

    # An empty search must not truncate the previous export.
    previous = output.read_bytes()
    html = '<div class="srp-save-null-search">No results</div>'
    runpy.run_path( str( script ), run_name = "__main__" )
    assert output.read_bytes() == previous
