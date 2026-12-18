# Название проекта

Тема №24: **Кофейня**. Меню кофейни и заказы.

| | |
| --- | --- |
| Главная сущность | Позиция меню |
| Связанная сущность (1:N) | Заказ |
| Фишка | Учёт остатков и автосписание при заказе |
| Стек | Python, Django, SQLite, FastAPI |

## Как запустить

```bash
git clone https://github.com/veronaudi/backend-shchegoleva-coffeplace
cd coffeeplace
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py loaddata fixtures/menu.json
python manage.py runserver
```

Сервис работает на `http://localhost:8000`. Запросы для демонстрации лежат в `requests.http`.

## Эндпоинты

| Метод | Путь | Что делает | Ответ |
| --- | --- | --- | --- |
| GET | `/health` | Проверка, что сервис жив | 200 `{"status":"ok"}` |
| POST | `/api/items` | Создать позицию в меню | 201 и объект с `id`; 400 при ошибке |
| GET | `/api/items` | Список позиций (фильтры: ?available=true, ?category=coffee) | 200 |
| GET | `/api/items/{id}` | Получить позицию | 200; 404 |
| PATCH | `/api/items/{id}` | Изменить (цена, остаток, описание) | 200; 400; 404 |
| DELETE | `/api/items/{id}` | Удалить | 204; 404 |
| POST | `/api/orders` | Создать заказ (списывает остатки; 409 если позиции нет в наличии) | 201 и объект заказа с `id`; 400; 409 |
| GET | `/api/orders` | Список заказов (фильтры: ?status=new, ?date=2025-01-01) | 200 |
| GET | `/api/orders/{id}` | Получить один заказ с составом | 200; 404 |
| PATCH | `/api/orders/{id}` | Изменить статус заказа (new → paid → done; cancelled возвращает остатки) | 200; 400; 404 |
| DELETE | `/api/orders/{id}` | Удалить заказ (с возвратом остатков, если не был выполнен) | 204; 404 |

## ER-диаграмма


```mermaid
erDiagram
    ITEMS ||--o{ ORDERS : "1:N"
    ITEMS {
        int id PK
        string name
        float price
        bool is_available
        string category
        int stock
        string description
    }
    ORDERS {
        int id PK
        int item_id FK
        string client
        int quantity
        string time_create
    }
```

## Интерфейс

<!-- С лабы 4: скриншот, например ![Интерфейс](docs/screenshot.png) -->
