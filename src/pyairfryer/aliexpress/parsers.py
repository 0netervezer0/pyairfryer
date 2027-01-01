import re
from functools import cached_property
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlencode, urljoin, urlparse

from playwright.sync_api import Page
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from .._base import (
    DEFAULT_RETRY,
    BaseProductParser,
    BaseSearchParser,
    RetryPolicy,
    SearchResult,
    UnexpectedPageError,
)

ORIGIN = "https://www.aliexpress.com"
ITEM = re.compile( r"/item/([0-9]+)\.html" )
CHALLENGE = '#captcha, #nocaptcha, #baxia-dialog-content, iframe[src*="punish"]'
EMPTY = '.search-no-result, [class*="noResult--"], [class*="no-result--"]'
CARDS = 'a[href*="/item/"]'
PROPERTIES = '.product-prop, [class*="specification--prop--"]'
DESCRIPTION = '#product-description, .detail-desc-decorate-richtext'
SELLER = '.shop-name, [class*="store-header--storeName"], a[href*="/store/"]'


def _blocked( url: str, title: str | None ) -> bool:
    parsed = urlparse( url )
    return (
        parsed.hostname in { "login.aliexpress.com", "passport.aliexpress.com" }
        or "/punish" in parsed.path
        or parsed.path.startswith( ( "/login/", "/p/captcha/" ) )
        or ( title or "" ).strip().lower() in {
            "captcha", "access denied", "security verification", "slide to verify",
        }
    )


def _valid( url: str, title: str | None ) -> bool:
    parsed = urlparse( url )
    return (
        parsed.scheme in { "http", "https" }
        and re.fullmatch( r"(?:(?:www|[a-z]{2})\.)?aliexpress\.com", parsed.netloc ) is not None
        and not _blocked( url, title )
    )


def is_expected_product_page( url: str, page_title: str | None = None ) -> bool:
    return _valid( url, page_title ) and bool( ITEM.fullmatch( urlparse( url ).path ) )


def is_expected_search_page(
    url: str, keywords: str, page_title: str | None = None
) -> bool:
    if not _valid( url, page_title ):
        return False
    parsed = urlparse( url )
    query = parse_qs( parsed.query, keep_blank_values = True )
    if parsed.path == "/wholesale":
        return query.get( "SearchText" ) == [ keywords ]
    slug = "-".join( keywords.lower().split() )
    return unquote( parsed.path ).lower() == f"/w/wholesale-{ slug }.html"


def _text( value: object ) -> str:
    return " ".join( value.split() ) if isinstance( value, str ) else ""


def _results( cards: list ) -> list[SearchResult]:
    results = []
    seen = set()
    for card in cards:
        if not isinstance( card, dict ):
            continue
        title = _text( card.get( "title" ) )
        price = _text( card.get( "price" ) )
        link = urljoin( ORIGIN, _text( card.get( "link" ) ) )
        if not title or not price or not is_expected_product_page( link ):
            continue
        path = urlparse( link ).path
        if path not in seen:
            seen.add( path )
            results.append( SearchResult( title, price, ORIGIN + path ) )
    if cards and not results:
        raise UnexpectedPageError( "Could not read AliExpress search cards" )
    return results


class _AliExpressParser:
    page: Page
    ready: str

    def _challenge( self, url: str, title: str ) -> bool:
        return _blocked( url, title ) or bool( self.page.locator( CHALLENGE ).count() )

    def _navigate( self, url: str ) -> None:
        super()._navigate( url )
        if self._challenge( self.page.url, self.page.title() ):
            return
        try:
            self.page.wait_for_function(
                """selector => document.querySelector(selector) !== null ||
                    location.hostname === 'login.aliexpress.com' ||
                    location.pathname.includes('/punish') ||
                    Array.isArray(window._dida_config_?._init_data_?.data?.root?.fields?.mods?.itemList?.content)""",
                arg = self.ready + ", " + CHALLENGE,
                timeout = 10_000,
            ).dispose()
        except PlaywrightTimeoutError:
            pass


class SearchParser( _AliExpressParser, BaseSearchParser ):
    ready = f'{ CARDS } [class*="price-sale"], { CARDS } [class*="priceSale"], { EMPTY }'

    def __init__(
        self,
        keywords: str,
        *,
        headless: bool = False,
        page: Page | None = None,
        profile_dir: str | Path | None = None,
        retry: RetryPolicy = DEFAULT_RETRY,
    ):
        self.keywords = keywords.strip()
        if not self.keywords:
            raise ValueError( "Search keywords cannot be empty" )
        super().__init__(
            ORIGIN + "/wholesale?" + urlencode( { "SearchText": self.keywords } ),
            lambda url, title: is_expected_search_page( url, self.keywords, title ),
            "AliExpress search page",
            is_challenge = self._challenge,
            retry = retry,
            headless = headless,
            page = page,
            profile_dir = profile_dir,
        )

    def _read_results( self ) -> list[SearchResult]:
        cards = self.page.evaluate(
            """() => window._dida_config_?._init_data_?.data?.root?.fields?.mods?.itemList?.content
                ?.map(item => ({
                    title: item?.title?.displayTitle,
                    price: item?.prices?.salePrice?.formattedPrice,
                    link: '/item/' + item?.productId + '.html'
                }))"""
        )
        if cards:
            try:
                return _results( cards )
            except UnexpectedPageError:
                pass
        if cards == [] or self.page.locator( EMPTY ).count():
            return []
        rendered = self.page.locator( CARDS ).evaluate_all(
            """links => links.map(a => ({
                title: a.querySelector('h3')?.textContent || a.title || a.querySelector('img')?.alt,
                price: a.querySelector('[class*="price-sale"], [class*="priceSale"]')?.textContent,
                link: a.getAttribute('href')
            }))"""
        )
        if not rendered:
            raise UnexpectedPageError( "Missing AliExpress search data" )
        return _results( rendered )


class ProductParser( _AliExpressParser, BaseProductParser ):
    ready = f"{ PROPERTIES }, { DESCRIPTION }, { SELLER }"

    def __init__(
        self,
        product_url: str,
        *,
        headless: bool = False,
        page: Page | None = None,
        profile_dir: str | Path | None = None,
        retry: RetryPolicy = DEFAULT_RETRY,
    ):
        if not is_expected_product_page( product_url ):
            raise ValueError( "Expected an AliExpress.com product URL" )
        self.product_url = product_url
        super().__init__(
            product_url,
            lambda url, title: is_expected_product_page( url, title )
            and urlparse( url ).path == urlparse( product_url ).path,
            "AliExpress product page",
            is_challenge = self._challenge,
            retry = retry,
            headless = headless,
            page = page,
            profile_dir = profile_dir,
        )

    @cached_property
    def _specifics( self ) -> list[tuple[str, str]]:
        rows = self.page.locator( PROPERTIES ).evaluate_all(
            """rows => rows.map(row => [
                row.querySelector('.property-title, [class*="propName"]')?.textContent,
                row.querySelector('.property-desc, [class*="propDesc"]')?.textContent
            ])"""
        )
        return [
            ( label, value ) for key, raw in rows
            if ( label := _text( key ).rstrip( ": " ) ) and ( value := _text( raw ) )
        ]

    def parse_specifics_labels( self ) -> list[str]:
        return [ label for label, _ in self._specifics ]

    def parse_specifics_values( self ) -> list[str]:
        return [ value for _, value in self._specifics ]

    def parse_description( self ) -> str:
        section = self.page.locator( DESCRIPTION ).first
        if not section.count():
            return ""
        section.scroll_into_view_if_needed()
        return section.inner_text().strip()

    def parse_seller_name( self ) -> str:
        return next( ( name for raw in self.page.locator( SELLER ).all_inner_texts()
                       if ( name := _text( raw ) ) ), "" )
