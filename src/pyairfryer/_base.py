import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
from typing import Self

from playwright.sync_api import Page, Response, sync_playwright


@dataclass( frozen = True, slots = True )
class SearchResult:
    title: str
    price: str
    url: str


class UnexpectedPageError( RuntimeError ):
    """Navigation ended on an unexpected or blocked page."""


class AccessBlockedError( UnexpectedPageError ):
    """The site returned a verification page or denied access."""


@dataclass( frozen = True, slots = True )
class RetryPolicy:
    max_attempts: int = 3
    delay_seconds: float = 3.0
    on_challenge: Callable[[Page], None] | None = None

    def __post_init__( self ):
        if self.max_attempts < 1 or self.delay_seconds < 0:
            raise ValueError(
                "Expected positive max_attempts and non-negative retry delay"
            )


DEFAULT_RETRY = RetryPolicy()


def verify_page(
    probe: Callable[[], tuple[str, str]],
    reload_page: Callable[[str], None],
    expected_url: str,
    validator: Callable[[str, str], bool],
    description: str,
    policy: RetryPolicy = DEFAULT_RETRY,
    *,
    on_block: Callable[[], None] | None = None,
) -> None:
    # The first page is already loaded. Retry only if validation fails.
    for attempt in range( policy.max_attempts ):
        try:
            url, title = probe()
            if validator( url, title ):
                return
            raise UnexpectedPageError(
                f"Failed to open { description } at { expected_url!r }, got { url!r } (title: { title })"
            )
        except UnexpectedPageError as error:
            if attempt + 1 == policy.max_attempts:
                raise
            if isinstance( error, AccessBlockedError ):
                # Reloading an unresolved check can restart it from scratch.
                if on_block is None:
                    raise
                on_block()
        # Space out retries for unexpected redirects without changing the first delay.
        time.sleep( policy.delay_seconds * ( attempt + 1 ) )
        reload_page( expected_url )


class BrowserParser:
    def __init__(
        self,
        url: str,
        validator: Callable[[str, str], bool],
        description: str,
        *,
        is_challenge: Callable[[str, str], bool],
        retry: RetryPolicy = DEFAULT_RETRY,
        headless: bool = True,
        page: Page | None = None,
        profile_dir: str | Path | None = None,
    ):
        if page is not None and profile_dir is not None:
            raise ValueError( "Pass either page or profile_dir" )
        # If setup fails, close only the resources created by this parser.
        # Leave the caller's tab open.
        with ExitStack() as stack:
            if page is None:
                playwright = stack.enter_context( sync_playwright() )
                if profile_dir is None:
                    browser = playwright.chromium.launch( headless = headless )
                    stack.callback( browser.close )
                    context = browser.new_context()
                else:
                    directory = Path( profile_dir ).expanduser().resolve()
                    directory.mkdir( mode = 0o700, parents = True, exist_ok = True )
                    context = playwright.chromium.launch_persistent_context(
                        directory, headless = headless
                    )
                stack.callback( context.close )
                page = context.pages[ 0 ] if context.pages else context.new_page()
            self.page = page

            def probe() -> tuple[str, str]:
                title = self.page.title()
                current = self.page.url
                if is_challenge( current, title ):
                    raise AccessBlockedError(
                        f"Access blocked on { description }: HTTP { self._status } at { current } (title: { title })"
                    )
                return current, title

            self._navigate( url )
            verify_page(
                probe,
                self._navigate,
                url,
                validator,
                description,
                retry,
                on_block = ( lambda: retry.on_challenge( self.page ) )
                if retry.on_challenge
                else None,
            )

            # After validation, stop() takes over resource cleanup.
            self._resources = stack.pop_all()

    _status: int = 200

    def _navigate( self, url: str ) -> None:
        response = self.page.goto( url, wait_until = "domcontentloaded", timeout = 30_000 )
        self._check_response( response )

    def _check_response( self, response: Response | None ) -> None:
        self._status = response.status if response else 200
        if response is None:
            return
        if response.status in ( 403, 429 ):
            # A denial or rate limit ends navigation before the retry loop.
            cooldown = response.headers.get( "retry-after" )
            detail = f", Retry-After: { cooldown }" if cooldown else ""
            raise AccessBlockedError( f"HTTP { response.status } at { response.url }{ detail }" )
        elif response.status >= 400:
            raise UnexpectedPageError( f"HTTP { response.status } at { response.url }" )

    def __enter__( self ) -> Self:
        return self

    def __exit__( self, exc_type, exc, traceback ) -> None:
        self.stop()

    def stop( self ) -> None:
        self._resources.close()


class BaseSearchParser( BrowserParser, ABC ):
    _results: tuple[SearchResult, ...] | None = None

    @abstractmethod
    def _read_results( self ) -> list[SearchResult]: ...

    def parse_results( self ) -> list[SearchResult]:
        # Use a single snapshot to keep titles, prices and URLs aligned
        # even if the page changes between calls.
        if self._results is None:
            self._results = tuple( self._read_results() )
        return list( self._results )

    def parse_titles( self ) -> list[str]:
        return [ item.title for item in self.parse_results() ]

    def parse_prices( self ) -> list[str]:
        return [ item.price for item in self.parse_results() ]

    def parse_urls( self ) -> list[str]:
        return [ item.url for item in self.parse_results() ]


class BaseProductParser( BrowserParser, ABC ):
    @abstractmethod
    def parse_specifics_labels( self ) -> list[str]: ...

    @abstractmethod
    def parse_specifics_values( self ) -> list[str]: ...

    @abstractmethod
    def parse_description( self ) -> str: ...

    @abstractmethod
    def parse_seller_name( self ) -> str: ...
