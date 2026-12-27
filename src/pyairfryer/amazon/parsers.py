import re
from collections.abc import Callable, Iterable
from time import monotonic
from urllib.parse import ParseResult, parse_qs, urlencode, urljoin, urlparse

from playwright.sync_api import ElementHandle, Page

from .._base import (
    DEFAULT_RETRY,
    BaseProductParser,
    BaseSearchParser,
    RetryPolicy,
    SearchResult,
    UnexpectedPageError,
    verify_page,
)

ORIGIN = "https://www.amazon.com"
ASIN = re.compile( r"[A-Z0-9]{10}" )
PRODUCT_PATH = re.compile( r"/(?:(?:[^/]+/)?dp|gp/product)/([A-Z0-9]{10})(?:/.*)?" )
CARD_SELECTOR = '[data-component-type="s-search-result"]'
PRICE_SELECTOR = '.a-price:not(.a-text-price):not([data-a-strike="true"])'
EMPTY_SELECTOR = '[data-component-type="s-no-results"], .s-no-results, #noResultsTitle'
RESULT_TIMEOUT_SECONDS = 10


def _is_challenge( url: str, title: str ) -> bool:
    return urlparse( url ).path.lower().startswith( "/errors/validatecaptcha" ) or (
        title.strip().lower() in {
            "robot check", "amazon robot check", "amazon captcha", "captcha",
            "access denied", "sorry! something went wrong!",
        }
    )


def _valid_page( url: ParseResult, title: str | None ) -> bool:
    return (
        url.scheme in { "https", "http" }
        and url.netloc in { "www.amazon.com", "amazon.com" }
        and not _is_challenge( url.geturl(), title or "" )
    )


def is_expected_search_page(
    url: str, keywords: str, page_title: str | None = None
) -> bool:
    parsed = urlparse( url )
    return (
        _valid_page( parsed, page_title )
        and parsed.path in { "/s", "/s/" }
        and parse_qs( parsed.query ).get( "k" ) == [ keywords ]
    )


def is_expected_product_page( url: str, page_title: str | None = None ) -> bool:
    parsed = urlparse( url )
    return _valid_page( parsed, page_title ) and bool( PRODUCT_PATH.fullmatch( parsed.path ) )


def wait_for_expected_page(
    probe: Callable[[], tuple[str, str]],
    reload_page: Callable[[str], None],
    expected_url: str,
    keywords: str,
    *,
    page_validator: Callable[[str, str | None], bool] | None = None,
    page_description: str = "search page",
    max_attempts: int = 3,
    retry_delay_seconds: float = 3.0,
) -> None:
    validator = page_validator or (
        lambda url, title: is_expected_search_page( url, keywords, title )
    )
    verify_page(
        probe, reload_page, expected_url, validator,
        f"Amazon { page_description }", RetryPolicy( max_attempts, retry_delay_seconds ),
    )


def _text( node: ElementHandle | None ) -> str:
    return " ".join( ( node.text_content() or "" ).split() ) if node else ""


def _row( card: ElementHandle, blocked: tuple[str, ...] ) -> tuple[str, str] | None:
    title = _text( card.query_selector( "h2" ) )
    price_node = card.query_selector( PRICE_SELECTOR )
    if not title or title in blocked or price_node is None:
        return None

    # Amazon renders the same amount twice, once for screen readers.
    price = _text( price_node.query_selector( ".a-offscreen" ) ) or _text( price_node )
    if not price or price in blocked:
        return None
    return title, price


def parse_result_rows(
    cards: Iterable[ElementHandle], blocked_markers: tuple[str, ...] = ()
) -> list[tuple[str, str]]:
    return [ row for card in cards if ( row := _row( card, blocked_markers ) ) ]


def _product_url( card: ElementHandle ) -> str | None:
    # Prefer the card's ASIN over advertising redirects and related links.
    asin = card.get_attribute( "data-asin" ) or ""
    if ASIN.fullmatch( asin ):
        return f"{ ORIGIN }/dp/{ asin }"
    for link in card.query_selector_all( "a[href]" ):
        url = urljoin( ORIGIN, link.get_attribute( "href" ) or "" )
        if is_expected_product_page( url ):
            return url
    return None


def _results( cards: Iterable[ElementHandle] ) -> list[SearchResult]:
    results = []
    for card in cards:
        row = _row( card, () )
        if row and ( url := _product_url( card ) ):
            results.append( SearchResult( *row, url ) )
    return results


def parse_urls_from_cards( cards: Iterable[ElementHandle] ) -> list[str]:
    return [ item.url for item in _results( cards ) ]


class _AmazonParser:
    page: Page

    def _challenge( self, url: str, title: str ) -> bool:
        # Some verification forms keep the original URL and a generic title.
        return _is_challenge( url, title ) or bool(
            self.page.locator( '#captchacharacters, form[action*="validateCaptcha"]' ).count()
        )


class SearchParser( _AmazonParser, BaseSearchParser ):
    def __init__(
        self,
        keywords: str,
        *,
        headless: bool = False,
        page: Page | None = None,
        retry: RetryPolicy = DEFAULT_RETRY,
    ):
        self.keywords = keywords.strip()
        if not self.keywords:
            raise ValueError( "Search keywords cannot be empty" )
        url = ORIGIN + "/s?" + urlencode( { "k": self.keywords } )
        super().__init__(
            url,
            lambda url, title: is_expected_search_page( url, self.keywords, title ),
            "Amazon search page",
            is_challenge = self._challenge,
            retry = retry,
            headless = headless,
            page = page,
        )

    def _read_results( self ) -> list[SearchResult]:
        deadline = monotonic() + RESULT_TIMEOUT_SECONDS
        while True:
            if self.page.locator( EMPTY_SELECTOR ).first.is_visible():
                return []
            cards = self.page.query_selector_all( CARD_SELECTOR )
            if results := _results( cards ):
                return results
            if monotonic() >= deadline:
                break
            self.page.wait_for_timeout( 500 )

        area = self.page.locator( CARD_SELECTOR )
        links = area.locator( 'a[href*="/dp/"], a[href*="/gp/product/"]' ).count()
        raise UnexpectedPageError(
            f"Could not read Amazon results after { RESULT_TIMEOUT_SECONDS }s "
            f"(cards={ len( cards ) }, titles={ area.locator( 'h2' ).count() }, "
            f"prices={ area.locator( PRICE_SELECTOR ).count() }, "
            f"item links={ links }, "
            f"page title={ self.page.title()!r })."
        )


class ProductParser( _AmazonParser, BaseProductParser ):
    def __init__(
        self,
        product_url: str,
        *,
        headless: bool = False,
        page: Page | None = None,
        retry: RetryPolicy = DEFAULT_RETRY,
    ):
        if not is_expected_product_page( product_url ):
            raise ValueError( "Expected an Amazon.com /dp/ or /gp/product/ URL" )
        self.product_url = product_url
        super().__init__(
            product_url,
            is_expected_product_page,
            "Amazon product page",
            is_challenge = self._challenge,
            retry = retry,
            headless = headless,
            page = page,
        )

    def _specifics( self ) -> list[tuple[str, str]]:
        rows = self.page.locator(
            "#productOverview_feature_div tr, #poExpander tr, "
            ".prodDetTable tr, #productDetails_techSpec_section_1 tr, "
            "#productDetails_detailBullets_sections1 tr"
        )
        # Read collapsed tables too, keeping each label paired with its own cell.
        cells = rows.evaluate_all(
            """rows => rows.map(row => Array.from(row.cells, cell => {
                const copy = cell.cloneNode(true);
                copy.querySelectorAll('script, style, noscript').forEach(node => node.remove());
                return copy.textContent;
            }))"""
        )
        pairs = []
        for row in cells:
            if len( row ) == 2:
                label, value = ( " ".join( cell.split() ) for cell in row )
                if label and value and ( label, value ) not in pairs:
                    pairs.append( ( label, value ) )
        return pairs

    def parse_specifics_labels( self ) -> list[str]:
        return [ label for label, _ in self._specifics() ]

    def parse_specifics_values( self ) -> list[str]:
        return [ value for _, value in self._specifics() ]

    def parse_description( self ) -> str:
        description = _text( self.page.query_selector( "#productDescription" ) )
        if description:
            return description
        bullets = self.page.query_selector_all( "#feature-bullets li" )
        return "\n".join( text for bullet in bullets if ( text := _text( bullet ) ) )

    def parse_seller_name( self ) -> str:
        for selector in (
            "#merchantInfoFeature_feature_div .offer-display-feature-text-message",
            "#sellerProfileTriggerId",
            "#merchant-info a",
        ):
            if seller := _text( self.page.query_selector( selector ) ):
                return seller
        return ""
