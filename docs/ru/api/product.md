# ProductParser

[English](../../api/product.md) · **Русский**

Открывает страницу товара при создании экземпляра и сохраняет переданный адрес в `product.product_url`.

```text
ebay.ProductParser(product_url, *, headless=False, page=None, retry=RetryPolicy())
amazon.ProductParser(product_url, *, headless=False, page=None, retry=RetryPolicy())
aliexpress.ProductParser(product_url, *, headless=False, page=None, profile_dir=None, retry=RetryPolicy())
```

## Параметры

**product_url** (`str`) — полный HTTP- или HTTPS-адрес. Удобнее всего использовать `item.url` из [SearchResult](search.md). При неподходящем адресе конструктор вызывает `ValueError` до запуска браузера.

| Модуль | Домен с необязательным www | Допустимый путь |
| --- | --- | --- |
| `ebay` | ebay.com | `/itm/` с непустым продолжением |
| `amazon` | amazon.com | `/dp/B012345678`, `/name/dp/B012345678` или `/gp/product/B012345678` |
| `aliexpress` | aliexpress.com | `/item/123.html` с числовым идентификатором |

ASIN состоит из десяти заглавных латинских букв или цифр. AliExpress также принимает двухбуквенные поддомены, например `de.aliexpress.com`, и сверяет путь после перенаправления с исходным.

Остальные параметры описаны в разделах [Управление браузером](browser.md) и [RetryPolicy](errors.md).

## Методы

| Вызов | Возвращает | Если данных нет |
| --- | --- | --- |
| `parse_seller_name()` | `str`, имя магазина или продавца | `""` |
| `parse_description()` | `str`, текст описания | `""` на Amazon и AliExpress, возможен тайм-аут на eBay |
| `parse_specifics_labels()` | `list[str]`, названия свойств в порядке страницы | `[]` |
| `parse_specifics_values()` | `list[str]`, значения свойств в порядке страницы | `[]` |

### Особенности чтения

- **eBay** читает названия и значения независимо. Сверяйте длину списков. Для описания парсер ждёт тело документа в iframe `#desc_ifr` до 10 секунд, затем возможен `playwright.sync_api.TimeoutError`.
- **Amazon** объединяет строки обзора и технических таблиц, включая свёрнутые. Сохраняет непустые пары из двух ячеек и удаляет точные повторы. Если основное описание пустое, возвращает пункты списка особенностей через перевод строки.
- **AliExpress** при первом обращении к характеристикам запоминает полные пары, убирая конечное двоеточие у названий. Описание прокручивается в область просмотра. Если раздел содержит только изображения, текст может быть пустым.

## Пример

```python
from pyairfryer import aliexpress

with aliexpress.SearchParser( "usb hub" ) as search:
    items = search.parse_results()
    if items:
        with aliexpress.ProductParser( items[ 0 ].url, page = search.page ) as product:
            print( product.parse_seller_name() )
            print( product.parse_description() )
            print( product.parse_specifics_labels() )
            print( product.parse_specifics_values() )
```

Прочитайте нужные поля до следующего перехода во вкладке. Для нескольких ссылок см. [обход товаров](../examples.md).
