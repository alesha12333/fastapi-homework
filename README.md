# Объявления купли/продажи на FastAPI

Домашнее задание «Создание REST API на FastAPI», часть 1.
Python 3.12, FastAPI, Pydantic и SQLite.

## Запуск через Docker

В папке проекта выполните команду при запущенном Docker Desktop или Docker Engine с Compose.

```sh
docker compose up --build
```

API доступно по адресу http://127.0.0.1:8000, Swagger UI — http://127.0.0.1:8000/docs.
База данных хранится в томе `advertisements_data` и сохраняется после `docker compose down`.

## Локальный запуск в Windows

```powershell
py -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

При локальном запуске SQLite создаётся в `data/advertisements.sqlite3`.
Переменная окружения `DATABASE_PATH` позволяет указать другой путь.

## Методы

| Метод | Путь | Результат |
|---|---|---|
| POST | /advertisement | Создание, 201 и заголовок Location |
| PATCH | /advertisement/{advertisement_id} | Частичное обновление, 200 |
| DELETE | /advertisement/{advertisement_id} | Удаление, 204 |
| GET | /advertisement/{advertisement_id} | Получение объявления, 200 |
| GET | /advertisement | Поиск, 200 и массив объявлений |

Пример тела POST для ввода в Swagger UI.

```json
{
  "title": "Продам лист стальной 09Г2С",
  "description": "Толщина 8 мм, партия 2 тонны",
  "price": 75000.50,
  "author": "Алексей"
}
```

Обязательны `title`, `description`, `price`, `author`. Текстовые поля должны содержать непустой текст.
Цена неотрицательная, до 10 цифр в целой части и до двух знаков после запятой.
В базе цена хранится в целых копейках, в JSON-ответе возвращается десятичной строкой.
`id` и `created_at` формируются сервером. Дата записывается в UTC.

Для PATCH передайте только изменяемые поля, например `{"price": 72000}`.
Пустой объект, неизвестные поля, явное `null` и некорректные данные возвращают 422.
Получение, обновление и удаление отсутствующего объявления возвращают 404.

## Поиск

| Параметр | Условие |
|---|---|
| title | Часть заголовка без учёта регистра |
| description | Часть описания без учёта регистра |
| author | Часть имени автора без учёта регистра |
| price | Точная цена |
| min_price | Минимальная цена включительно |
| max_price | Максимальная цена включительно |
| created_at | Дата создания в формате YYYY-MM-DD, UTC |

Фильтры объединяются по условию И. Без фильтров возвращаются все объявления по возрастанию id.
Если совпадений нет, возвращается `[]`.

Примеры запросов для Swagger UI или браузера после создания объявлений.

```text
GET /advertisement?title=сталь&max_price=80000
GET /advertisement?author=Алексей&min_price=1000&max_price=90000
GET /advertisement?created_at=2026-12-11
GET /advertisement/1
```
