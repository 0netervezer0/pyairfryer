# RetryPolicy и ошибки

[English](../../api/errors.md) · **Русский**

`pyairfryer.RetryPolicy(max_attempts=3, delay_seconds=3.0, on_challenge=None)` — неизменяемые настройки проверки страницы. Передайте экземпляр через `retry=` при создании каждого парсера.

| Параметр | Тип | Значение |
| --- | --- | --- |
| `max_attempts` | `int` | Общее число попыток с учётом первой. Единица отключает повторы |
| `delay_seconds` | `float` | Пауза перед повтором с номером N равна N × delay_seconds |
| `on_challenge` | `Callable[[Page], None]` или `None` | Обработчик проверки, которому передаётся текущая вкладка |

При `max_attempts < 1` или `delay_seconds < 0` возникает `ValueError`. По умолчанию при неожиданном перенаправлении парсер ждёт 3 секунды, заново открывает исходный адрес и при необходимости повторяет переход через 6 секунд.

## Диагностика

| Ситуация | Поведение |
| --- | --- |
| HTTP 403, 429 или страница eBay `/splashui/mitigation` | Сразу возникает `AccessBlockedError`. Значение заголовка `Retry-After`, если он есть при 403 или 429, включается в сообщение |
| Другой HTTP-статус от 400 | Сразу возникает `UnexpectedPageError` |
| Проверка пользователя или перенаправление AliExpress на распознанную страницу входа | Без обработчика или при последней попытке возникает `AccessBlockedError` |
| Адрес не прошёл проверку после всех попыток | `UnexpectedPageError` |
| Нет распознаваемой выдачи | `UnexpectedPageError` при чтении. Политика навигации не повторяет сбор данных |
| Превышены 30 секунд перехода к DOMContentLoaded | Возможен `playwright.sync_api.TimeoutError` |

При HTTP 200 на `/splashui/challenge` eBay получает до 15 секунд на автоматическое перенаправление. Указанные интервалы относятся к отдельным этапам. Общее время работы может быть больше.

`AccessBlockedError` наследует `UnexpectedPageError`, а тот — `RuntimeError`. Обрабатывайте частный случай первым. При отказе в доступе остановите сбор. Для eBay и Amazon при ошибке чтения сравните счётчики карточек, названий, цен и ссылок в сообщении. Ноль ссылок сам по себе возможен, если адрес строится из идентификатора.

```python
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from pyairfryer import AccessBlockedError, UnexpectedPageError, RetryPolicy, ebay

try:
    with ebay.SearchParser( "laptop", retry = RetryPolicy( max_attempts = 1 ) ) as search:
        print( search.parse_results() )
except AccessBlockedError as error:
    print( "Доступ ограничен", error )
except UnexpectedPageError as error:
    print( "Проверьте адрес и разметку", error )
except PlaywrightTimeoutError as error:
    print( "Истекло время ожидания", error )
```

## Ручная проверка

Обработчик вызывается только при распознанной проверке, если осталась попытка. После возврата из функции парсер выдержит паузу и заново откроет исходный адрес.

```python
from pyairfryer import RetryPolicy, ebay

def review( page ):
    print( page.title() )
    input( "Пройдите проверку в браузере и нажмите Enter " )

policy = RetryPolicy( max_attempts = 2, on_challenge = review )
with ebay.SearchParser( "laptop", headless = False, retry = policy ) as search:
    print( search.parse_titles() )
```
