# Вспомогательные функции

[English](../../api/helpers.md) · **Русский**

## Проверка URL

Все три модуля экспортируют две функции. Они работают со строками без сетевых запросов. Необязательный заголовок помогает выявить страницу проверки доступа. Возвращаемое значение `True` не гарантирует наличия данных в браузере.

```text
is_expected_search_page(url: str, keywords: str, page_title: str | None = None) -> bool
is_expected_product_page(url: str, page_title: str | None = None) -> bool
```

Первая функция сопоставляет URL с запросом в исходном текстовом виде. Вторая проверяет [формат ссылки товара](product.md).

| Модуль | Пример пути поиска для `air fryer` |
| --- | --- |
| `ebay` | `/sch/i.html?_nkw=air+fryer` |
| `amazon` | `/s?k=air+fryer` |
| `aliexpress` | `/wholesale?SearchText=air+fryer` или `/w/wholesale-air-fryer.html` |

```pycon
>>> from pyairfryer import aliexpress, ebay
>>> aliexpress.is_expected_search_page("https://de.aliexpress.com/w/wholesale-air-fryer.html", "Air fryer")
True
>>> ebay.is_expected_product_page("https://www.ebay.com/itm/123", "Robot Check")
False
```

## Чтение отдельных карточек

Только **eBay** и **Amazon**. Параметр `cards` принимает итерируемую коллекцию объектов `playwright.sync_api.ElementHandle`. Функции читают переданные элементы сразу.

```text
ebay.parse_result_rows(cards, blocked_markers=("Shop on eBay", "to")) -> list[tuple[str, str]]
amazon.parse_result_rows(cards, blocked_markers=()) -> list[tuple[str, str]]
ebay.parse_urls_from_cards(cards) -> list[str]
amazon.parse_urls_from_cards(cards) -> list[str]
```

`parse_result_rows` возвращает пары названия и цены даже при отсутствии ссылки. Если одно из полей пустое или полностью совпало с элементом кортежа `blocked_markers`, пара пропускается. Явно переданный кортеж заменяет стандартный.

`parse_urls_from_cards` возвращает ссылки только полных карточек со стандартными фильтрами. Длина списков может различаться. Для связи полей по индексу используйте [SearchParser.parse_results()](search.md).

```python
from pyairfryer import amazon

with amazon.SearchParser( "usb hub" ) as search:
    search.parse_results()
    cards = search.page.query_selector_all( '[data-component-type="s-search-result"]' )
    print( amazon.parse_result_rows( cards ) )
    print( amazon.parse_urls_from_cards( cards ) )
```

## wait_for_expected_page

Только **eBay** и **Amazon**. Функция проверяет уже открытую страницу и возвращает `None` при успехе.

```text
wait_for_expected_page(probe, reload_page, expected_url, keywords, *,
                       page_validator=None, page_description="search page",
                       max_attempts=3, retry_delay_seconds=3.0) -> None
```

- `probe()` возвращает пару строк `(url, title)` при каждой проверке.
- `reload_page(expected_url)` открывает ожидаемый адрес перед следующей попыткой.
- `keywords` нужен стандартной проверке поиска. При передаче `page_validator(url, title)` используется результат этой функции. Для товара передайте `is_expected_product_page` и пустую строку вместо запроса.
- `page_description` задаёт название страницы в сообщении об ошибке.
- `max_attempts` и `retry_delay_seconds` следуют [правилам повторов](errors.md). После последней неуспешной проверки возникает `UnexpectedPageError`.

Пример без браузера имитирует один переход с главной страницы на выдачу.

```python
from pyairfryer import ebay

history = [ "https://www.ebay.com/" ]
target = "https://www.ebay.com/sch/i.html?_nkw=laptop"
ebay.wait_for_expected_page(
    lambda: ( history[ -1 ], "eBay" ),
    history.append,
    target,
    "laptop",
    retry_delay_seconds = 0,
)
assert history[ -1 ] == target
```
