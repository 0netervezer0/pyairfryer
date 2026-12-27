import json

import pytest
from playwright.sync_api import sync_playwright

from pyairfryer import AccessBlockedError, RetryPolicy, UnexpectedPageError, temu


@pytest.fixture
def page():
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            yield browser.new_page( java_script_enabled = False )
        finally:
            browser.close()


def serve( page, store ):
    payload = json.dumps( { "store": store } )
    html = f"<script>window.rawData={ payload };window.extra=1;</script>"
    page.route( "**/*", lambda route: route.fulfill( content_type = "text/html", body = html ) )


def test_cards( page ):
    item = { "title": "Laptop", "priceInfo": { "priceStr": "$50" } }
    serve( page, { "goodsList": [
        { "data": { **item, "goodsId": 123 } },
        { "data": { **item, "seoLinkUrl": "https://example.com/test-g-123.html" } },
        { "data": { "title": "No price", "goodsId": 456 } },
        {},
    ] } )
    with temu.SearchParser( "a & b", page = page ) as search:
        assert page.url.endswith( "search_key=a+%26+b" )
        assert search.parse_urls() == [ "https://www.temu.com/goods.html?goods_id=123" ]
        with temu.ProductParser( search.parse_urls()[ 0 ], page = page ) as product:
            assert product.parse_seller_name() == product.parse_description() == ""


def test_empty_and_unknown( page, monkeypatch ):
    monkeypatch.setattr( "pyairfryer.temu.parsers.PAGE_TIMEOUT_MS", 300 )
    serve( page, { "filtersStore": { "hasResult": False } } )
    with temu.SearchParser( "missing", page = page ) as search:
        assert search.parse_results() == []
    page.unroute( "**/*" )
    page.route( "**/*", lambda route: route.fulfill( content_type = "text/html", body = "?" ) )
    with temu.SearchParser( "missing", page = page ) as search, pytest.raises( UnexpectedPageError ):
        search.parse_results()


def test_challenge( page ):
    page.route( "**/*", lambda route: route.fulfill(
        content_type = "text/html", body = "<title>Security Verification</title>"
    ) )
    with pytest.raises( AccessBlockedError ):
        temu.SearchParser( "laptop", page = page )


def test_validation():
    assert temu.is_expected_product_page( "https://temu.com/de-en/item-g-123.html?x=1" )
    assert not temu.is_expected_product_page( "https://temu.com/goods.html?goods_id=abc" )
    assert not temu.is_expected_search_page( "https://temu.com/search_result.html?search_key=a", "b" )
    with pytest.raises( ValueError ):
        temu.SearchParser( " " )
    with pytest.raises( ValueError ):
        temu.ProductParser( "https://temu.com.example.org/item-g-123.html" )


def test_delayed_login_and_retry( page ):
    tab = page.context.browser.new_page()
    challenges = []

    def respond( route ):
        if route.request.url.endswith( "/login.html" ):
            body = "<title>Sign in</title>"
        elif not challenges:
            body = "<script>setTimeout(() => location.href = '/login.html', 100)</script>"
        else:
            body = """<script>setTimeout(() => window.rawData = {store: {goodsList: [
                {data: {title: 'Laptop', goodsId: 123, priceInfo: {priceStr: '$30'}}}
            ]}}, 100)</script>"""
        route.fulfill( content_type = "text/html", body = body )

    tab.route( "**/*", respond )
    retry = RetryPolicy( 2, 0, lambda current: challenges.append( current.url ) )
    with temu.SearchParser( "laptop", page = tab, retry = retry ) as search:
        assert challenges == [ "https://www.temu.com/login.html" ]
        assert search.parse_prices() == [ "$30" ]
    tab.close()


def test_rendered_cards( page ):
    html = """
    <div class="js-search-goodsList">
      <div data-tooltip="goodContainer-123">
        <a href="/de-en/item-g-123.html"><h2 aria-label="Laptop">Sale Laptop</h2></a>
        <div data-type="price"><span>352</span><span>,69</span><span>€</span></div>
      </div>
    </div>"""
    page.route( "**/*", lambda route: route.fulfill( content_type = "text/html; charset=utf-8", body = html ) )
    with temu.SearchParser( "laptop", page = page ) as search:
        assert search.parse_titles() == [ "Laptop" ]
        assert search.parse_prices() == [ "352,69€" ]


def test_guest_verification( page ):
    tab = page.context.browser.new_page()
    seen = []

    def respond( route ):
        if route.request.url.endswith( "/" ):
            body = "<script>location.href='/bgn_verification.html'</script>"
        elif route.request.url.endswith( "/bgn_verification.html" ):
            body = "<title>Security Verification</title>"
        elif route.request.url.endswith( "/guest.html" ):
            body = '<form action="/search_result.html"><input id="searchInput" name="search_key"></form>'
        else:
            body = '<script>window.rawData={"store":{"goodsList":[]}}</script>'
        route.fulfill( content_type = "text/html", body = body )

    def verify( current ):
        seen.append( current.url )
        current.goto( "https://www.temu.com/guest.html" )

    tab.route( "**/*", respond )
    retry = RetryPolicy( 2, 0, verify )
    with temu.SearchParser( "a & b", page = tab, retry = retry, via_homepage = True ) as search:
        assert seen == [ "https://www.temu.com/bgn_verification.html" ]
        assert search.parse_results() == []
    tab.close()


def test_persistent_guest_profile( tmp_path, monkeypatch ):
    profile = tmp_path / "guest"
    navigate = temu.SearchParser._navigate

    def navigate_offline( self, url ):
        self.page.route( "**/*", lambda route: route.fulfill(
            content_type = "text/html",
            body = '<script>window.rawData={"store":{"goodsList":[]}}</script>',
        ) )
        navigate( self, url )

    monkeypatch.setattr( temu.SearchParser, "_navigate", navigate_offline )
    with temu.SearchParser( "laptop", headless = True, profile_dir = profile ) as first:
        first.page.evaluate( """() => {
            localStorage.setItem('test', 'remembered');
            document.cookie = 'guest=1; max-age=3600; path=/';
        }""" )
        with pytest.raises( ValueError, match = "profile_dir" ):
            temu.SearchParser( "laptop", page = first.page, profile_dir = profile )

    with temu.SearchParser( "laptop", headless = True, profile_dir = profile ) as second:
        assert second.page.evaluate( "localStorage.getItem('test')" ) == "remembered"
        assert second.page.evaluate( "document.cookie" ) == "guest=1"
