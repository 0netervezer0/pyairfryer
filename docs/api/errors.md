# RetryPolicy and errors

**English** · [Русский](../ru/api/errors.md)

`pyairfryer.RetryPolicy(max_attempts=3, delay_seconds=3.0, on_challenge=None)` stores immutable page validation settings. Pass it as `retry=` to each parser.

| Parameter | Type | Meaning |
| --- | --- | --- |
| `max_attempts` | `int` | Total attempts including the first. Set to 1 to disable retries |
| `delay_seconds` | `float` | Delay before retry N is N × delay_seconds |
| `on_challenge` | `Callable[[Page], None]` or `None` | Verification callback receiving the current tab |

Values of `max_attempts < 1` or `delay_seconds < 0` raise `ValueError`. After an unexpected redirect, the defaults give a 3-second pause before reopening the original URL and a 6-second pause before the last attempt.

## Troubleshooting

| Condition | Behavior |
| --- | --- |
| HTTP 403, 429 or eBay `/splashui/mitigation` | Immediate `AccessBlockedError`. The message includes any `Retry-After` header for 403 or 429 |
| Other HTTP status of 400 or above | Immediate `UnexpectedPageError` |
| Verification challenge or recognized AliExpress sign-in redirect | `AccessBlockedError` without a callback or on the last attempt |
| Destination still invalid after all attempts | `UnexpectedPageError` |
| Unrecognized results | `UnexpectedPageError` while reading. The navigation policy does not retry extraction |
| Navigation exceeds 30 seconds waiting for DOMContentLoaded | Possible `playwright.sync_api.TimeoutError` |

For HTTP 200 at `/splashui/challenge`, eBay has up to 15 seconds to redirect automatically. Each timeout applies to a separate stage, so total runtime can be longer.

`AccessBlockedError` inherits from `UnexpectedPageError`, which inherits from `RuntimeError`. Catch the specific error first. Stop collecting data if access is denied. For eBay and Amazon reading errors, compare the counts of cards, titles, prices and links in the message. Zero links can be valid if IDs supply the URLs.

```python
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from pyairfryer import AccessBlockedError, UnexpectedPageError, RetryPolicy, ebay

try:
    with ebay.SearchParser( "laptop", retry = RetryPolicy( max_attempts = 1 ) ) as search:
        print( search.parse_results() )
except AccessBlockedError as error:
    print( "Access denied", error )
except UnexpectedPageError as error:
    print( "Check the URL and layout", error )
except PlaywrightTimeoutError as error:
    print( "Timed out", error )
```

## Manual verification

The callback runs only when a challenge is detected and another attempt remains. After the callback returns, the parser waits and opens the original URL again.

```python
from pyairfryer import RetryPolicy, ebay

def review( page ):
    print( page.title() )
    input( "Complete verification in the browser and press Enter " )

policy = RetryPolicy( max_attempts = 2, on_challenge = review )
with ebay.SearchParser( "laptop", headless = False, retry = policy ) as search:
    print( search.parse_titles() )
```
