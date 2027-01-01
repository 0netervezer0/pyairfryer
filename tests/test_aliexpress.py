from unittest.mock import MagicMock

import pytest
from playwright.sync_api import sync_playwright

from pyairfryer import AccessBlockedError, SearchResult, UnexpectedPageError, aliexpress

URL = "https://www.aliexpress.com/item/123.html"


def test_validation():
    assert aliexpress.is_expected_product_page( URL + "?spm=test" )
    assert aliexpress.is_expected_search_page(
        "https://de.aliexpress.com/w/wholesale-air-fryer.html", "Air fryer"
    )
    assert not aliexpress.is_expected_search_page(
        "https://www.aliexpress.com/wholesale?SearchText=wrong", "laptop"
    )
    with pytest.raises( ValueError ):
        aliexpress.SearchParser( " " )
    with pytest.raises( ValueError ):
        aliexpress.ProductParser( "https://aliexpress.com.example.org/item/123.html" )


@pytest.fixture
def page():
    tab = MagicMock()
    tab.goto.return_value.status = 200
    tab.title.return_value = "AliExpress"
    tab.locator.return_value.count.return_value = 0
    tab.url = "https://www.aliexpress.com/wholesale?SearchText=a+%26+b"
    return tab


def test_search( page ):
    card = { "title": " Air  fryer ", "price": "$50", "link": "/item/123.html?x=1" }
    page.evaluate.return_value = [
        card, card, {}, None, { **card, "link": "https://example.org/item/1.html" },
        { **card, "price": None, "link": "/item/2.html" },
    ]
    with aliexpress.SearchParser( " a & b ", page = page ) as search:
        assert page.goto.call_args.args[ 0 ] == page.url
        assert search.parse_results() == [ SearchResult( "Air fryer", "$50", URL ) ]
        assert search.parse_urls() == [ URL ]
        page.evaluate.assert_called_once()
    page.close.assert_not_called()


def test_empty_and_unknown( page ):
    page.evaluate.return_value = []
    with aliexpress.SearchParser( "a & b", page = page ) as search:
        assert search.parse_results() == []
    page.evaluate.return_value = None
    page.locator.return_value.evaluate_all.return_value = []
    with aliexpress.SearchParser( "a & b", page = page ) as search, pytest.raises( UnexpectedPageError ):
        search.parse_results()


def test_challenge( page ):
    page.url = "https://login.aliexpress.com/"
    with pytest.raises( AccessBlockedError ):
        aliexpress.SearchParser( "laptop", page = page )


def test_specifics( page ):
    page.url = URL
    page.locator.return_value.evaluate_all.return_value = [
        [ "Power:", " 1500 W " ], [ "Color", None ], [ None, "Black" ],
    ]
    with aliexpress.ProductParser( URL, page = page ) as product:
        assert product.parse_specifics_labels() == [ "Power" ]
        assert product.parse_specifics_values() == [ "1500 W" ]


@pytest.mark.parametrize( "structured", [ True, False ] )
def test_browser( structured ):
    search_html = """
        <a href="/item/123.html?spm=x"><h3>Fryer</h3>
        <div class="price-sale"><span>$</span><span>50</span></div></a>"""
    if structured:
        search_html = """
            <script>
            const content = [{productId: '123', title: {displayTitle: 'Fryer'},
                prices: {salePrice: {formattedPrice: '$50'}}}];
            window._dida_config_ = {_init_data_: {data: {root: {fields: {
                mods: {itemList: {content}}
            }}}}};
            </script>"""
    product_html = """
        <div class="product-prop"><span class="property-title">Power:</span>
        <span class="property-desc">1500 W</span></div>
        <div id="product-description">Compact</div><a class="shop-name">Shop</a>"""
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        tab = browser.new_page()
        tab.route( "**/*", lambda route: route.fulfill(
            content_type = "text/html",
            body = product_html if route.request.url == URL else search_html,
        ) )
        with aliexpress.SearchParser( "fryer", page = tab ) as search:
            assert search.parse_results() == [ SearchResult( "Fryer", "$50", URL ) ]
        with aliexpress.ProductParser( URL, page = tab ) as product:
            assert product.parse_specifics_labels() == [ "Power" ]
            assert product.parse_specifics_values() == [ "1500 W" ]
            assert product.parse_description() == "Compact"
            assert product.parse_seller_name() == "Shop"
        browser.close()
