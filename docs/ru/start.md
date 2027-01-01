# Первые шаги

[English](../start.md) · **Русский**

## Установка из исходников

В корне репозитория создайте окружение с Python 3.12 или новее. Команды для macOS и Linux выполняются в одном терминале.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
python -m playwright install chromium
```

В Windows PowerShell используйте `py -m venv .venv` и `.\.venv\Scripts\Activate.ps1`, затем выполните последние две команды. Chromium устанавливается отдельно для Playwright. Он нужен и в фоновом режиме.

## От поиска до продавца

Сохраните пример как `first_search.py` и запустите `python first_search.py`. Откроется окно Chromium.

```python
from pyairfryer import ebay

with ebay.SearchParser( "mechanical keyboard" ) as search:
    results = search.parse_results()
    print( "Получено товаров", len( results ) )

    if results:
        first = results[ 0 ]
        print( first.title, first.price, first.url )
        with ebay.ProductParser( first.url, page = search.page ) as product:
            print( product.parse_seller_name() or "Продавец не указан" )
```

Число строк отражает количество полных карточек в снимке. Сайт может сообщить о большем числе совпадений. При пустой выдаче условие `if results` пропустит переход к товару. Если сайт показал проверку доступа, см. [обработку ошибок](api/errors.md).

## Проверка без доступа к площадкам

Проверьте импорт и формат записи из интерактивной оболочки Python. Этот пример не запускает браузер.

```pycon
>>> from pyairfryer import SearchResult, amazon
>>> item = SearchResult("USB hub", "$19.99", "https://www.amazon.com/dp/B012345678")
>>> item.price
'$19.99'
>>> amazon.is_expected_product_page(item.url)
True
```

Далее можно [сохранить выдачу](examples.md) или изучить [правила отбора карточек](api/search.md).
