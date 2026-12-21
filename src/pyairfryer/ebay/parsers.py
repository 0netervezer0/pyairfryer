from collections.abc import Callable, Iterable
from urllib.parse import ParseResult, parse_qs, urlencode, urljoin, urlparse

from playwright.sync_api import ElementHandle, Page

from .._base import (
    DEFAULT_RETRY,
    BaseProductParser,
    BaseSearchParser,
    RetryPolicy,
    SearchResult,
    verify_page,
)

# eBay can serve a challenge at the original URL with HTTP 200.
# Check the page title to catch these cases.
BLOCKED_PAGE_MARKERS = (
    "browser check",
    "verify you are human",
    "verify you're a human",
    "security check",
    "request blocked",
    "error page | ebay",
    "pardon our interruption",
    "checking your browser",
    "verify your identity",
    "robot check",
)


def _is_challenge( url: str, title: str ) -> bool:
    return urlparse( url ).path.startswith( "/splashui/" ) or any(
        marker in title.lower() for marker in BLOCKED_PAGE_MARKERS
    )


def _valid_page( url: ParseResult, page_title: str | None ) -> bool:
    title = page_title or ""
    return (
        url.scheme in { "https", "http" }
        and url.netloc in { "www.ebay.com", "ebay.com" }
        and not _is_challenge( url.geturl(), title )
    )


def is_expected_search_page(
    url: str, keywords: str, page_title: str | None = None
) -> bool:
    parsed = urlparse( url )
    return (
        _valid_page( parsed, page_title )
        and parsed.path in { "/sch/i.html", "/sch/i.html/" }
        and parse_qs( parsed.query ).get( "_nkw" ) == [ keywords ]
    )


def is_expected_product_page( url: str, page_title: str | None = None ) -> bool:
    parsed = urlparse( url )
    return (
        _valid_page( parsed, page_title )
        and parsed.path.startswith( "/itm/" )
        and bool( parsed.path.removeprefix( "/itm/" ).strip( "/" ) )
    )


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
        probe,
        reload_page,
        expected_url,
        validator,
        f"eBay { page_description }",
        RetryPolicy( max_attempts, retry_delay_seconds ),
    )


PLACEHOLDERS = ( "Shop on eBay", "to" )


def _row( card: ElementHandle, blocked: tuple[str, ...] ) -> tuple[str, str] | None:
    title_node = card.query_selector( ".s-card__title" )
    price_node = card.query_selector( ".s-card__price" )
    if title_node is None or price_node is None:
        return None

    # Strip the link hint only when it appears at the end of the title.
    title = (
        title_node.inner_text()
        .strip()
        .removesuffix( "Opens in a new window or tab" )
        .rstrip()
    )
    price = price_node.inner_text().strip()
    if not title or not price or title in blocked or price in blocked:
        return None
    return title, price


def parse_result_rows(
    cards: Iterable[ElementHandle], blocked_markers: tuple[str, ...] = PLACEHOLDERS
) -> list[tuple[str, str]]:
    return [ row for card in cards if ( row := _row( card, blocked_markers ) ) ]


def _results( cards: Iterable[ElementHandle] ) -> list[SearchResult]:
    results = []

    # Read all fields from the same card and skip cards without a product link.
    for card in cards:
        row = _row( card, PLACEHOLDERS )
        if row is None:
            continue
        link = card.query_selector( ".s-card__link[href]" )
        if link is None:
            continue
        href = ( link.get_attribute( "href" ) or "" ).strip()
        url = urljoin( "https://www.ebay.com/", href )
        if is_expected_product_page( url ):
            results.append( SearchResult( *row, url ) )
    return results


def parse_urls_from_cards( cards: Iterable[ElementHandle] ) -> list[str]:
    return [ item.url for item in _results( cards ) ]


class SearchParser( BaseSearchParser ):
    def __init__(
        self,
        keywords: str,
        *,
        headless: bool = True,
        page: Page | None = None,
        retry: RetryPolicy = DEFAULT_RETRY,
    ):
        self.keywords = keywords.strip()
        if not self.keywords:
            raise ValueError( "Search keywords cannot be empty" )
        url = "https://www.ebay.com/sch/i.html?" + urlencode( { "_nkw": self.keywords } )
        super().__init__(
            url,
            lambda url, title: is_expected_search_page( url, self.keywords, title ),
            "eBay search page",
            is_challenge = _is_challenge,
            retry = retry,
            headless = headless,
            page = page,
        )

    def _read_results( self ) -> list[SearchResult]:
        return _results( self.page.query_selector_all( ".s-card" ) )


class ProductParser( BaseProductParser ):
    def __init__(
        self,
        product_url: str,
        *,
        headless: bool = True,
        page: Page | None = None,
        retry: RetryPolicy = DEFAULT_RETRY,
    ):
        if not is_expected_product_page( product_url ):
            raise ValueError( "Expected an eBay product URL on ebay.com/itm/" )
        self.product_url = product_url
        super().__init__(
            product_url,
            is_expected_product_page,
            "eBay product page",
            is_challenge = _is_challenge,
            retry = retry,
            headless = headless,
            page = page,
        )

    def _specifics( self, selector: str ) -> list[str]:
        area = self.page.locator( ".ux-layout-section-evo__item--description-list" )
        return area.locator( selector ).all_inner_texts()

    def parse_specifics_labels( self ) -> list[str]:
        return self._specifics( ".ux-labels-values__labels" )

    def parse_specifics_values( self ) -> list[str]:
        return self._specifics( ".ux-labels-values__values" )

    def parse_description( self ) -> str:
        # The seller description lives in a separate document inside an iframe.
        return (
            self.page.frame_locator( "#desc_ifr" )
            .locator( "body" )
            .inner_text( timeout = 10_000 )
        )

    def parse_seller_name( self ) -> str:
        names = self.page.locator(
            ".x-store-information__header .ux-textspans--BOLD"
        ).all_inner_texts()
        return names[ 0 ].strip() if names else ""
