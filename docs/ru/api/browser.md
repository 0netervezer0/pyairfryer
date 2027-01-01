# Управление браузером

[English](../../api/browser.md) · **Русский**

Оба класса используют синхронный API Playwright. Конструктор сразу переходит на указанный адрес. Атрибут `parser.page` содержит активный объект `playwright.sync_api.Page`.

| Параметр | Тип и значение по умолчанию | Поведение |
| --- | --- | --- |
| `headless` | `bool = False` | При `True` новый Chromium запускается без окна |
| `page` | `Page \| None = None` | Переданная вкладка используется для перехода и остаётся открытой. Режим окна уже задан владельцем |
| `profile_dir` | `str \| Path \| None = None` | Только AliExpress. Путь к постоянному профилю Chromium |

## Закрытие ресурсов

`stop() -> None` освобождает ресурсы, созданные парсером. Повторный вызов допустим. При использовании `with` метод вызывается автоматически, в том числе при исключении. В одном потоке закрывайте собственный сеанс перед запуском следующего или передавайте уже открытую вкладку.

```python
from pyairfryer import ebay

search = ebay.SearchParser( "usb hub", headless = True )
try:
    items = search.parse_results()
finally:
    search.stop()
```

## Постоянный профиль AliExpress

По умолчанию сеанс временный. С `profile_dir` каталог создаётся при необходимости. Cookies и локальное хранилище могут сохраняться после закрытия. Храните каталог приватно и не открывайте один профиль одновременно в двух процессах.

```python
from pyairfryer import aliexpress

with aliexpress.SearchParser(
    "air fryer", profile_dir = ".playwright/aliexpress"
) as search:
    rows = search.parse_results()
    if rows:
        with aliexpress.ProductParser( rows[ 0 ].url, page = search.page ) as product:
            print( product.parse_seller_name() )
```

Передача `page` вместе с `profile_dir` вызывает `ValueError`. Вкладка уже принадлежит нужному профилю. После закрытия вложенного парсера в ней останется товар. Сохранённый [снимок выдачи](search.md) по-прежнему доступен.

Скрипт `python example.py aliexpress` использует каталог `.playwright/aliexpress` рядом с `example.py`. Относительные пути в собственном коде отсчитываются от рабочего каталога.
