# Справочник API

[English](../../api/index.md) · **Русский**

Импортируйте модули площадок из корня пакета. В примерах ниже `market` обозначает один из этих модулей.

```python
from pyairfryer import aliexpress, amazon, ebay

market = aliexpress
```

| Объект | Назначение | Доступность |
| --- | --- | --- |
| [market.SearchParser](search.md) | Получить выдачу и отдельные столбцы | Все площадки |
| [market.ProductParser](product.md) | Прочитать продавца, описание и свойства | Все площадки |
| [page и stop()](browser.md) | Управлять сеансом Playwright | Оба класса |
| [market.is_expected_search_page](helpers.md) | Проверить адрес поиска и запрос | Все площадки |
| [market.is_expected_product_page](helpers.md) | Проверить адрес товара | Все площадки |
| [market.parse_result_rows](helpers.md) | Прочитать пары названий и цен | eBay, Amazon |
| [market.parse_urls_from_cards](helpers.md) | Получить ссылки полных карточек | eBay, Amazon |
| [market.wait_for_expected_page](helpers.md) | Проверить загруженную страницу с повторами | eBay, Amazon |

## Объекты пакета

Эти типы импортируются напрямую из `pyairfryer`.

| Тип | Назначение |
| --- | --- |
| [SearchResult](search.md) | Неизменяемая запись о товаре |
| [RetryPolicy](errors.md) | Настройки повторной навигации |
| [UnexpectedPageError](errors.md) | Неожиданная страница или ошибка чтения выдачи |
| [AccessBlockedError](errors.md) | Ограничение доступа или проверка пользователя |
