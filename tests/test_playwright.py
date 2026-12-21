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
                content_type = "text/html", body = "<title>Empty</title>"
            ),
        )
        self.page.goto( url )

    monkeypatch.setattr( ebay.SearchParser, "_navigate", navigate )
    with ebay.SearchParser( "empty" ) as parser:
        assert parser.parse_results() == []
    parser.stop()
    assert parser.page.is_closed()


def test_http_error( page ):
    page.route( "**/*", lambda route: route.fulfill( status = 503, body = "Unavailable" ) )
    with pytest.raises( UnexpectedPageError, match = "HTTP 503" ):
        ebay.SearchParser( "laptop", page = page )
    assert not page.is_closed()


@pytest.mark.parametrize( "status", [ 200, 403, 429 ] )
def test_challenge_recovery( page, status ):
    requests = []
    challenges = []

    def respond( route ):
        requests.append( route.request.url )
        if len( requests ) == 1:
            title = "Pardon Our Interruption" if status == 200 else "Denied"
            route.fulfill(
                status = status, content_type = "text/html", body = f"<title>{ title }</title>"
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


@pytest.mark.parametrize( "headers, expected", [ ( {}, 3 ), ( { "Retry-After": "60" }, 1 ) ] )
def test_retry_limit( page, headers, expected ):
    requests = []

    def respond( route ):
        requests.append( route.request.url )
        route.fulfill( status = 429, headers = headers, body = "Slow down" )

    page.route( "**/*", respond )
    with pytest.raises( AccessBlockedError, match = "429" ):
        ebay.SearchParser( "laptop", page = page, retry = RetryPolicy( delay_seconds = 0 ) )
    assert len( requests ) == expected
