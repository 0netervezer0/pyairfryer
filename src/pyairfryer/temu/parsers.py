import json
import re
from functools import cached_property
from pathlib import Path
from urllib.parse import ParseResult, parse_qs, urlencode, urljoin, urlparse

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

PAGE_TIMEOUT_MS = 10_000
ORIGIN = "https://www.temu.com"
LOCALE = r"/(?:[a-z]{2}(?:-[a-z]{2})?/)?"
SEARCH_PATH = re.compile( LOCALE + r"search_result\.html" )
GOODS_PATH = re.compile( LOCALE + r"goods\.html" )
PRODUCT_PATH = re.compile( LOCALE + r"(?:[^/]*-)?g-[0-9]+\.html" )


def _is_challenge( url: str, title: str | None ) -> bool:
    return urlparse( url ).path.endswith( ( "/bgn_verification.html", "/captcha.html", "/login.html" ) ) or (
        ( title or "" ).strip().lower() in {
            "captcha", "access denied", "security verification", "temu | security verification",
        }
    )


def _valid_page( url: ParseResult, title: str | None ) -> bool:
    return (
        url.scheme in { "https", "http" }
        and url.netloc in { "www.temu.com", "temu.com" }
        and not _is_challenge( url.geturl(), title )
    )


def is_expected_search_page(
    url: str, keywords: str, page_title: str | None = None
) -> bool:
    parsed = urlparse( url )
    return (
        _valid_page( parsed, page_title )
        and bool( SEARCH_PATH.fullmatch( parsed.path ) )
        and parse_qs( parsed.query ).get( "search_key" ) == [ keywords ]
    )


def is_expected_product_page( url: str, page_title: str | None = None ) -> bool:
    parsed = urlparse( url )
    if not _valid_page( parsed, page_title ):
        return False
    if GOODS_PATH.fullmatch( parsed.path ):
        ids = parse_qs( parsed.query ).get( "goods_id", [] )
        return len( ids ) == 1 and bool( re.fullmatch( "[0-9]+", ids[ 0 ] ) )
    return bool( PRODUCT_PATH.fullmatch( parsed.path ) )


def _text( value: object ) -> str:
    return " ".join( value.split() ) if isinstance( value, str ) else ""


def _product_url( data: dict ) -> str | None:
    link = urljoin( ORIGIN, _text( data.get( "seoLinkUrl" ) ) )
    if is_expected_product_page( link ) and PRODUCT_PATH.fullmatch( urlparse( link ).path ):
        return ORIGIN + urlparse( link ).path
    goods_id = str( data.get( "goodsId" ) )
    if re.fullmatch( "[0-9]+", goods_id ):
        return f"{ ORIGIN }/goods.html?goods_id={ goods_id }"
    return None


class _TemuParser:
    page: Page

    def _navigate( self, url: str ) -> None:
        super()._navigate( url )
        self._wait_for_data()

    def _wait_for_data( self ) -> None:
        # A successful navigation can initially return an empty shell, then
        # redirect to login. Wait here so RetryPolicy.on_challenge still applies.
        if not _is_challenge( self.page.url, self.page.title() ):
            try:
                self.page.wait_for_function(
                    r"""() => window.rawData?.store != null ||
                        Array.from(document.scripts).some(s => /window\.rawData\s*=\s*\{\s*"store"\s*:/.test(s.textContent)) ||
                        !!document.querySelector('.js-search-goodsList [data-type="price"], #captcha, iframe[src*="bgn_verification.html"]') ||
                        /\/(login|captcha|bgn_verification)\.html$/.test(location.pathname)""",
                    timeout = PAGE_TIMEOUT_MS,
                    polling = 200,
                ).dispose()
            except PlaywrightTimeoutError:
                pass

    def _challenge( self, url: str, title: str ) -> bool:
        return _is_challenge( url, title ) or bool(
            self.page.locator( '#captcha, iframe[src*="bgn_verification.html"]' ).count()
        )

    @cached_property
    def _store( self ) -> dict:
        # Read the runtime object when available, or decode the saved inline
        # assignment without executing scripts in offline documents.
        state = self.page.evaluate(
            r"""() => {
                if (window.rawData?.store) return window.rawData.store;
                for (const script of document.scripts) {
                    const match = /window\.rawData\s*=\s*(?=\{)/.exec(script.textContent);
                    if (match) return script.textContent.slice(match.index + match[0].length);
                }
                return null;
            }"""
        )
        if isinstance( state, dict ):
            return state
        if state:
            try:
                data, _ = json.JSONDecoder().raw_decode( state )
            except json.JSONDecodeError:
                data = {}
            if isinstance( data.get( "store" ), dict ):
                return data[ "store" ]
        if is_expected_product_page( self.page.url ):
            raise UnexpectedPageError( "Missing or invalid Temu product data" )
        return {}


class SearchParser( _TemuParser, BaseSearchParser ):
    def __init__(
        self,
        keywords: str,
        *,
        via_homepage: bool = False,
        headless: bool = False,
        page: Page | None = None,
        profile_dir: str | Path | None = None,
        retry: RetryPolicy = DEFAULT_RETRY,
    ):
        self.via_homepage = via_homepage
        self.keywords = keywords.strip()
        if not self.keywords:
            raise ValueError( "Search keywords cannot be empty" )
        url = ORIGIN + "/search_result.html?" + urlencode( { "search_key": self.keywords } )
        super().__init__(
            url,
            lambda url, title: is_expected_search_page( url, self.keywords, title ),
            "Temu search page",
            is_challenge = self._challenge,
            retry = retry,
            headless = headless,
            page = page,
            profile_dir = profile_dir,
        )

    def _navigate( self, url: str ) -> None:
        if not self.via_homepage:
            super()._navigate( url )
            return

        # Keep the homepage, any manual verification and the search in one tab.
        if is_expected_search_page( self.page.url, self.keywords ):
            self._wait_for_data()
            return
        field = self.page.locator( "#searchInput" )
        if not _valid_page( urlparse( self.page.url ), self.page.title() ) or not field.is_visible():
            response = self.page.goto( ORIGIN + "/", wait_until = "domcontentloaded" )
            self._check_response( response )
        try:
            self.page.wait_for_function(
                r"""() => document.querySelector('#searchInput:enabled, #captcha') ||
                    /\/(login|captcha|bgn_verification)\.html$/.test(location.pathname)""",
                timeout = PAGE_TIMEOUT_MS,
            ).dispose()
            if self._challenge( self.page.url, self.page.title() ):
                return
            if not _valid_page( urlparse( self.page.url ), self.page.title() ):
                raise UnexpectedPageError( "Unexpected Temu homepage redirect" )
            field.fill( self.keywords, timeout = PAGE_TIMEOUT_MS )
            field.press( "Enter", timeout = PAGE_TIMEOUT_MS )
            self.page.wait_for_url(
                lambda current: is_expected_search_page( current, self.keywords )
                or _is_challenge( current, None ),
                wait_until = "domcontentloaded",
                timeout = PAGE_TIMEOUT_MS,
            )
        except PlaywrightTimeoutError as error:
            if self._challenge( self.page.url, self.page.title() ):
                return
            raise UnexpectedPageError( "Temu search form did not open results" ) from error
        self._wait_for_data()

    def _read_results( self ) -> list[SearchResult]:
        if ( self._store.get( "filtersStore" ) or {} ).get( "hasResult" ) is False:
            return []
        cards = self._store.get( "goodsList" )
        if not isinstance( cards, list ) or not cards:
            # Client-rendered results may exist only in the DOM.
            rendered = self.page.locator(
                '.js-search-goodsList [data-tooltip^="goodContainer-"]'
            ).evaluate_all(
                """cards => cards.map(card => ({
                    title: card.querySelector('h2')?.getAttribute('aria-label') ||
                           card.getAttribute('data-tooltip-title'),
                    price: card.querySelector('[data-type="price"]')?.textContent,
                    link: card.querySelector('a[href]')?.getAttribute('href')
                }))"""
            )
            if rendered:
                cards = [ { "data": {
                    "title": row[ "title" ], "priceInfo": { "priceStr": row[ "price" ] },
                    "seoLinkUrl": row[ "link" ],
                } } for row in rendered ]
            elif not isinstance( cards, list ):
                raise UnexpectedPageError(
                    f"Missing Temu search data at { urlparse( self.page.url ).path } "
                    f"(title={ self.page.title()!r })"
                )
        results = []
        for card in cards:
            data = card.get( "data" ) if isinstance( card, dict ) else None
            if not isinstance( data, dict ):
                continue
            title = _text( data.get( "title" ) )
            price = _text( ( data.get( "priceInfo" ) or {} ).get( "priceStr" ) )
            if title and price and ( url := _product_url( data ) ):
                results.append( SearchResult( title, price, url ) )
        if cards and not results:
            raise UnexpectedPageError( f"Could not read Temu results (cards={ len( cards ) })" )
        return results


class ProductParser( _TemuParser, BaseProductParser ):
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
            raise ValueError( "Expected a Temu.com product URL" )
        self.product_url = product_url
        super().__init__(
            product_url,
            is_expected_product_page,
            "Temu product page",
            is_challenge = self._challenge,
            retry = retry,
            headless = headless,
            page = page,
            profile_dir = profile_dir,
        )

    @cached_property
    def _specifics( self ) -> list[tuple[str, str]]:
        pairs = []
        for prop in self._store.get( "goodsProperty" ) or []:
            label = _text( prop.get( "key" ) )
            values = prop.get( "values" ) or []
            value = ", ".join( text for item in values if ( text := _text( item ) ) )
            if label and value:
                pairs.append( ( label, value ) )
        return pairs

    def parse_specifics_labels( self ) -> list[str]:
        return [ label for label, _ in self._specifics ]

    def parse_specifics_values( self ) -> list[str]:
        return [ value for _, value in self._specifics ]

    def parse_description( self ) -> str:
        detail = self._store.get( "productDetail" ) or {}
        return "\n".join(
            text
            for floor in detail.get( "floorList" ) or []
            for item in floor.get( "items" ) or []
            if ( text := _text( item.get( "text" ) ) )
        )

    def parse_seller_name( self ) -> str:
        mall = self._store.get( "mall" ) or {}
        return _text( ( mall.get( "mallData" ) or {} ).get( "mallName" ) )
