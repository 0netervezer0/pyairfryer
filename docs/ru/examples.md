# Примеры

[English](../examples.md) · **Русский**

## Экспорт в CSV

В репозитории есть готовый скрипт `example.py`. Запустите одну из команд из корня проекта.

| Команда | Файл |
| --- | --- |
| `python example.py` или `python example.py ebay` | `output/results.csv` |
| `python example.py amazon` | `output/amazon.csv` |
| `python example.py aliexpress` | `output/aliexpress.csv` |

Скрипт ищет `laptop`, создаёт каталог при необходимости и перезаписывает CSV в UTF-8 со столбцами `Title`, `Price`, `URL`. Если поиск завершился ошибкой или вернул пустой список, прежний файл сохраняется. Через три секунды после записи скрипт открывает первый товар и печатает продавца и описание. Ошибка на этом этапе оставляет уже записанный CSV на диске.

## Перенос результатов в pandas

Для этого примера дополнительно установите `python -m pip install pandas`. Используйте `asdict`, поскольку у записей [SearchResult](api/search.md) нет `__dict__`.

```python
from dataclasses import asdict

import pandas as pd
from pyairfryer import amazon

with amazon.SearchParser( "usb hub", headless = True ) as search:
    rows = search.parse_results()

df = pd.DataFrame.from_records(
    [ asdict( row ) for row in rows ],
    columns = [ "title", "price", "url" ],
)
print( df.head() )
```

Явный список столбцов сохраняет структуру даже при пустой выдаче. Для расчёта средней цены сначала выберите одну валюту и определите, как обрабатывать диапазоны. Сортировка исходных строк сравнивает символы.

## Характеристики нескольких товаров

Сначала сохраните ссылки, затем передавайте вкладку каждому следующему парсеру. При необходимости меняйте задержку с учётом правил площадки.

```python
import time

from pyairfryer import amazon

with amazon.SearchParser( "usb hub", headless = True ) as search:
    for item in search.parse_results()[ :3 ]:
        time.sleep( 3 )
        with amazon.ProductParser( item.url, page = search.page ) as product:
            print( item.title, product.parse_seller_name() )
            labels = product.parse_specifics_labels()
            values = product.parse_specifics_values()
            for label, value in zip( labels, values, strict = True ):
                print( label, value )
```

Пары сохраняют повторяющиеся названия характеристик. Если число названий и значений различается, `strict = True` вызовет `ValueError`. Проверьте [особенности площадки](api/product.md) и состояние страницы перед повторным чтением.
