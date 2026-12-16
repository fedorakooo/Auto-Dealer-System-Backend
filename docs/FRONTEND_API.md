# Auto Dealer System — руководство для фронтенда

Документ описывает публичный HTTP API бэкенда (FastAPI), контракты запросов/ответов и правила интеграции. Базовый префикс всех маршрутов: **`/api/v1`**.

Интерактивная схема: после запуска сервера доступны **`/docs`** (Swagger UI) и **`/redoc`**.

---

## 1. Общие сведения

| Параметр | Значение |
|----------|----------|
| Формат | JSON (`Content-Type: application/json`), кроме явно указанных форм |
| Кодировка | UTF-8 |
| Даты/время | ISO 8601 (строки), например `2026-03-29T12:00:00Z` |
| Десятичные суммы | В JSON поля цен часто сериализуются как **строки** (например `"19999.00"`) из-за `Decimal` — парсите как число при необходимости |
| Идентификаторы | UUID в каноническом строковом виде; числовые id сущностей (город, дилерский центр, фича) — **integer** |

### CORS

В `main.py` разрешён origin **`http://localhost:3000`**, `credentials: true`. Для другого хоста порта/домена потребуется изменение на бэкенде.

### Здоровье сервиса

- `GET /api/v1/health` → `200`, тело: `{"status": "ok"}`

---

## 2. Аутентификация и сессии

### 2.1. Регистрация и вход

- **`POST /api/v1/auth/signup`** — тело JSON (`UserCreateRequest`), ответ `201` с объектом пользователя (без пароля).
- **`POST /api/v1/auth/signin`** и **`POST /api/v1/auth/login`** — эквивалентны.  
  **Не JSON**, а **`application/x-www-form-urlencoded`**:
  - `username` — email пользователя;
  - `password` — пароль.

Ответ `200`:

```json
{
  "access_token": "<JWT>",
  "refresh_token": "<JWT>",
  "auth_type": "BEARER"
}
```

- Access token — для вызова защищённых методов (см. ниже).
- Refresh token — для обновления пары токенов и для выхода.

Поле **`auth_type`** соответствует enum `AuthType` в коде — сейчас значение **`BEARER`** (верхний регистр).

### 2.2. Обновление и выход

- **`POST /api/v1/auth/refresh`** — форма: `refresh_token=<строка>`, ответ как у входа.
- **`POST /api/v1/auth/logout`** — форма: `refresh_token=<строка>`, ответ **`204`** без тела (инвалидация сессии на стороне Redis).

### 2.3. Заголовок Authorization

Защищённые эндпоинты используют **OAuth2 Bearer**. Передавайте:

```http
Authorization: Bearer <access_token>
```

Схема в коде привязана к `tokenUrl: /api/v1/auth/signin` (удобно для Swagger «Authorize»).

### 2.4. Что проверяет бэкенд в токене

- Тип токена в JWT — **ACCESS** (refresh для API не подходит).
- Пользователь существует и активен; при блокировке — `403` с `UserBlockedError`.
- При наличии `jti` в payload сессия должна быть активна в Redis, иначе `401`.

---

## 3. Роли и доступ (RBAC)

Роль пользователя в ответах API: строковое перечисление (нижний регистр), поле `role` в JSON — **`customer`**, **`employee`**, **`admin`** (см. `UserRole`).

Эндпоинты с `@PermissionChecker` при отсутствии роли — **`403`**, тело: `{"detail": "<сообщение>"}`.

Практические правила (по коду эндпоинтов и сервисов):

- **`GET /users`** — только `employee`, `admin`.
- **`DELETE /users/{id}`** — только `admin` (декоратор на маршруте).
- **`GET /orders`** (список): для `customer` бэкенд **принудительно** подставляет фильтр по `customer_id` текущего пользователя; явный чужой `customer_id` в query → **`403`** с текстом вроде *You can only view your own orders*. Если у пользователя нет записи customer — возвращается **пустой список** (`orders: []`, `total: 0`).
- **`PATCH /orders/{id}/status`**: в `OrderService` смена статуса разрешена только **`admin`** и **`employee`**; иначе **`400`** с бизнес-сообщением.
- **`PATCH /custom-orders/{id}/status`** — декоратор: `employee`, `admin`.
- **`GET /orders/dealership/{dealership_id}`**, **`GET /custom-orders/dealership/{dealership_id}`**, **`GET /test-drives/dealership/{dealership_id}`**, **`GET /test-drives/vehicle/{vehicle_id}`** — `employee`, `admin` (где указано в коде).

Часть маршрутов (например **`PATCH /orders/{id}`** без статуса) **не** обёрнута в `PermissionChecker`; ограничения следует смотреть в бизнес-логике сервиса и ответах `400`/`403`.

---

## 4. Формат ошибок

| HTTP | Когда | Тело (типично) |
|------|--------|----------------|
| `400` | Бизнес-правило, FK, уникальность | `{"detail": "<текст>"}` |
| `401` | Неверный логин/пароль, невалидный/просроченный токен, неверный refresh | `{"detail": "..."}` |
| `403` | Нет прав, заблокированный пользователь | `{"detail": "..."}` |
| `404` | Сущность не найдена | `{"detail": "..."}` |
| `409` | Конфликт (например email/телефон при создании пользователя) | `{"detail": "..."}` |
| `422` | Ошибка валидации Pydantic / FastAPI | `{"detail": "Request validation failed", "errors": [<массив ошибок полей>]}` |
| `500` | Внутренняя ошибка | `{"detail": "An unexpected error occurred"}` |
| `503` | Health / проверки зависимостей | `{"detail": "..."}` |

---

## 5. Перечисления (enum) для UI и запросов

### Роли

`customer` | `employee` | `admin` (в теле создания пользователя строка **регистронезависима**, в API приводится к enum).

### Статус заказа автомобиля (`OrderStatus`)

`pending_payment` · `processing` · `ready_for_pickup` · `completed` · `cancelled`

В query для списка заказов: параметр **`status`** (алиас поля `order_status` в коде).

### Статус кастом-заказа (`CustomOrderStatus`)

`pending_approval` · `confirmed` · `sent_to_factory` · `in_production` · `shipped` · `delivered` · `cancelled`

### Статус тест-драйва (`TestDriveStatus`)

`requested` · `confirmed` · `completed` · `cancelled`

### Тип привода модели (`DriveType`)

`FWD` · `RWD` · `AWD`

### Сортировка и пагинация (общие query)

- `page` — с **1**, `limit` — обычно **1…100** (в коде для списков по умолчанию `limit=20`).
- `sort_by` — зависит от ресурса (см. Swagger / enum в `filters.py`):
  - пользователи: `created_at`, `email`, `first_name`, `second_name`;
  - транспорт: `created_at`, `price`, `production_year`;
  - модели: `created_at`, `name`, **`production_year_start`**;
  - заказы: `created_at`, `final_price`, `status`.
- `order_by` — для пользователей, транспорта, моделей: enum **`asc`** / **`desc`** (`OrderField`).  
  Для **`GET /orders`** параметр называется **`order_by`**, тип **строка**, в сервис передаётся как `OrderField(order_by.lower())` (ожидаются значения вроде `asc` / `desc`).

---

## 6. Эндпоинты по ресурсам

Ниже пути указаны **без** префикса `/api/v1` — его нужно добавлять.

### 6.1. Пользователи — `/users`

| Метод | Путь | Тело | Примечание |
|-------|------|------|------------|
| POST | `/users` | `UserCreateRequest` | Регистрация (по смыслу близко к `/auth/signup`); возможен **`409`** при дубликате email/телефона |
| GET | `/users/{user_id}` | — | Bearer. Роли: `customer`, `employee`, `admin` |
| GET | `/users` | — | Пагинация + фильтры: `email`, `role`, `is_active`, сортировка. Роли: `employee`, `admin` |
| PATCH | `/users/{user_id}` | `UserUpdateRequest` | Роли: `customer`, `employee`, `admin`; чужой профиль по правилам сервиса |
| DELETE | `/users/{user_id}` | — | Только `admin` |

**UserCreateRequest:** `first_name`, `second_name`, `phone_number`, `email`, `password`, `role`.

**UserUpdateRequest:** `first_name`, `second_name`, `phone_number`, `email`, `is_active` (все опциональны, частичное обновление).

**UserResponse:** `id`, `first_name`, `second_name`, `phone_number`, `email`, `role`, `is_active`, `created_at`, `updated_at`.

**UsersResponse:** `{ "users": [...], "total": number }`.

### 6.2. Клиенты (профиль покупателя) — `/customers`

| Метод | Путь | Роли |
|-------|------|------|
| POST | `/customers` | `customer`, `employee`, `admin` |
| GET | `/customers/{customer_id}` | те же |
| GET | `/customers/user/{user_id}` | клиент по `user_id` |
| PATCH | `/customers/{customer_id}` | `CustomerUpdateRequest` |
| DELETE | `/customers/{customer_id}` | только `admin` |

**CustomerCreateRequest:** `first_name`, `second_name`, `phone_number`, `email`, `password`, опционально `date_of_birth`.

**CustomerUpdateRequest:** опционально `date_of_birth`.

**CustomerResponse:** `id`, `user_id`, `date_of_birth`.

Отдельного **`GET /customers`** (списка всех клиентов) в роутере **нет**.

### 6.3. Города — `/cities`

| Метод | Путь | Auth |
|-------|------|------|
| GET | `/cities/{city_id}` | нет |
| GET | `/cities` | нет — полный список |
| POST / PATCH / DELETE | … | `employee`/`admin`; DELETE — `admin` |

### 6.4. Дилерские центры — `/dealerships`

| Метод | Путь | Примечание |
|-------|------|------------|
| POST | `/dealerships` | `employee`, `admin` |
| GET | `/dealerships/{dealership_id}` | публично, `dealership_id`: int |
| GET | `/dealerships` | `page`, `limit`; ответ `dealerships` + `total` |
| GET | `/dealerships/active` | список активных (см. [раздел 8](#8-известные-особенности-маршрутизации)) |
| GET | `/dealerships/city/{city_id}` | список по городу |
| GET | `/dealerships/country/{country}` | список по стране |
| PATCH | `/dealerships/{dealership_id}` | `employee`, `admin` |
| DELETE | `/dealerships/{dealership_id}` | `admin` |

**DealershipResponse:** в т.ч. `name`, `address`, `city_id`, контакты, `latitude`/`longitude`, `is_active`, `updated_at`.

### 6.5. Модели автомобилей — `/models`

| Метод | Путь | Query (GET список) |
|-------|------|---------------------|
| POST | `/models` | `employee`, `admin` |
| GET | `/models/{model_id}` | — |
| GET | `/models` | `page`, `limit`, `name`, `is_in_production`, `body_type_id`, `engine_id`, сортировка |
| PATCH / DELETE | `/models/{model_id}` | `employee`/`admin`; DELETE — `admin` |

Модель содержит связи `body_type_id`, `engine_id`, `transmission_id`, характеристики (габариты, вес, привод и т.д.) — см. Swagger-схему `ModelResponse`.

### 6.6. Медиа моделей — `/model-media`

Изображения моделей хранятся в S3 (LocalStack в dev). В БД в поле `url` — S3 key; для клиента отдаётся прокси-URL `file_url`.

| Метод | Путь | Auth | Описание |
|-------|------|------|----------|
| POST | `/model-media/upload` | `employee`, `admin` | `multipart/form-data`: `file` (изображение), `model_id` (UUID), опционально `description`, `sort_order` (int, по умолчанию `0`). Форматы: `jpg`, `jpeg`, `png`, `webp`; до 10 MB. Ответ `201`: `ModelMediaResponse` |
| GET | `/model-media/model/{model_id}` | публично | Список медиа модели: `{ "media": [ModelMediaResponse] }` |
| GET | `/model-media/{media_id}/file` | публично | Бинарный поток изображения (`Content-Type` из S3) |
| PATCH | `/model-media/{media_id}` | `employee`, `admin` | Обновление `description`, `sort_order` (JSON `ModelMediaUpdateRequest`) |
| DELETE | `/model-media/{media_id}` | `admin` | Удаление записи и файла в S3 → **204** |
| DELETE | `/model-media/model/{model_id}` | `admin` | Удаление всех медиа модели и файлов в S3 → **204** |

**ModelMediaResponse:** `id`, `model_id`, `url` (S3 key), `file_url` (например `/api/v1/model-media/{id}/file`), `media_type` (`image` \| `video`), `description`, `sort_order`, `updated_at`.

При удалении модели (`DELETE /models/{model_id}`) связанные медиа и файлы в S3 удаляются автоматически.

### 6.7. Фичи — `/features`

| Метод | Путь |
|-------|------|
| POST | `/features` — create (`employee`, `admin`) |
| GET | `/features/{feature_id}` |
| GET | `/features` — все фичи |
| GET | `/features/model/{model_id}` |
| GET | `/features/custom-order/{custom_order_id}` |
| PATCH / DELETE | `/features/{feature_id}` — `employee`/`admin`; DELETE — `admin` |
| POST | `/features/model/{model_id}/attach` · `.../detach` — тело `{ "feature_id": int }` → **`204`** |
| POST | `/features/custom-order/{custom_order_id}/attach` · `.../detach` — `customer`, `employee`, `admin` → **`204`** |

### 6.8. Транспорт — `/vehicles`

| Метод | Путь | Примечание |
|-------|------|------------|
| POST | `/vehicles` | `employee`, `admin` |
| GET | `/vehicles/{vehicle_id}` | — |
| GET | `/vehicles` | фильтры: `model_id`, `dealership_id`, `is_active`, `min_price`, `max_price`, пагинация, сортировка |
| GET | `/vehicles/search` | см. [раздел 8](#8-известные-особенности-маршрутизации); query: `model_name`, `body_type`, `fuel_type`, `transmission_type`, `min_price` (по умолчанию `0`), `max_price` (по умолчанию большое число), `dealership_id` |
| GET | `/vehicles/dealership/{dealership_id}` | список на площадке |
| PATCH / DELETE | `/vehicles/{vehicle_id}` | `employee`, `admin` |

**VehicleResponse:** `id`, `model_id`, `dealership_id`, `vin`, год, цвета, `price`, `is_active`, `created_at`, `updated_at`, `model_name`, **`images`** — опциональный массив **URL строк** (часто относительных путей вида `/api/v1/model-media/{media_id}/file`, если в рантайме подключён сервис медиа).

### 6.9. Заказы — `/orders`

| Метод | Путь |
|-------|------|
| POST | `/orders` — `customer_id`, `vehicle_id`, `dealership_id`, `final_price` (роли: `customer`, `employee`, `admin`) |
| GET | `/orders/{order_id}` |
| GET | `/orders` — фильтры: `page`, `limit`, `sort_by`, `order_by`, `customer_id`, `dealership_id`, `status` |
| GET | `/orders/customer/{customer_id}` |
| GET | `/orders/dealership/{dealership_id}` — `employee`, `admin` |
| PATCH | `/orders/{order_id}` — `OrderUpdateRequest` (без отдельного RBAC-декоратора — см. сервис) |
| PATCH | `/orders/{order_id}/status` — `{ "status": "<OrderStatus>" }` |
| DELETE | `/orders/{order_id}` — правила удаления для `customer`/`employee`/`admin` в сервисе |

### 6.10. Кастомные заказы — `/custom-orders`

| Метод | Путь |
|-------|------|
| POST | `/custom-orders` — создание (роли: `customer`, `employee`, `admin`) |
| GET | `/custom-orders/{custom_order_id}` |
| GET | `/custom-orders/customer/{customer_id}` — ответ `CustomOrdersResponse` |
| GET | `/custom-orders/dealership/{dealership_id}` — `employee`, `admin` |
| PATCH | `/custom-orders/{custom_order_id}` — `CustomOrderUpdateRequest` |
| PATCH | `/custom-orders/{custom_order_id}/status` — `CustomOrderStatusUpdateRequest`; только `employee`, `admin` |
| DELETE | `/custom-orders/{custom_order_id}` |

Глобального **`GET /custom-orders`** (без фильтра customer/dealership) **нет**.

### 6.11. Отзывы — `/reviews`

| Метод | Путь | Примечание |
|-------|------|------------|
| POST | `/reviews` | Bearer; `customer`, `employee`, `admin` |
| GET | `/reviews/{review_id}` | публично |
| GET | `/reviews/model/{model_id}` | публично |
| GET | `/reviews/customer/{customer_id}` | публично |
| PATCH / DELETE | `/reviews/{review_id}` | Bearer; `customer`, `employee`, `admin` |

При создании: `customer_id`, `model_id`, `rating` 1…5, опционально `title`, `comment` — см. `ReviewCreateRequest` в OpenAPI.

### 6.12. Тест-драйвы — `/test-drives`

| Метод | Путь |
|-------|------|
| POST | `/test-drives` — `customer_id`, `vehicle_id`, `dealership_id`, `requested_datetime`, `notes` (и др. по схеме) |
| GET | `/test-drives/{test_drive_id}` |
| GET | `/test-drives/customer/{customer_id}` — ответ `TestDrivesResponse` |
| GET | `/test-drives/dealership/{dealership_id}` — `employee`, `admin` |
| GET | `/test-drives/vehicle/{vehicle_id}` — `employee`, `admin` |
| PATCH | `/test-drives/{test_drive_id}` — `TestDriveUpdateRequest` |
| PATCH | `/test-drives/{test_drive_id}/status` — только `employee`, `admin` |
| DELETE | `/test-drives/{test_drive_id}` |

### 6.13. Избранное — `/favorites`

| Метод | Путь | Тело |
|-------|------|------|
| POST | `/favorites` | `{ "customer_id", "vehicle_id" }` (`FavoriteAddRequest`) → **204** |
| DELETE | `/favorites` | то же (`FavoriteRemoveRequest`) → **204** |
| GET | `/favorites/customer/{customer_id}` | ответ `FavoritesResponse`: `vehicles: [VehicleResponse]` |

### 6.14. Логи и отчёты (MongoDB) — `/logs`

Все маршруты требуют **Bearer** (дополнительных проверок роли в коде эндпоинтов нет).

| Метод | Путь | Описание |
|-------|------|----------|
| GET | `/logs` | Поиск audit-логов: `start_time`, `end_time`, `user_id`, `event_type` (`USER_ACTION`, `DB_QUERY`, `ERROR`), `limit` (1…1000), `skip` |
| GET | `/logs/reports/activity` | `period`: `day` \| `week` \| `month`; `export`: `csv` \| `json` |
| GET | `/logs/reports/top-users` | `limit`, `export` |
| GET | `/logs/reports/crud-stats` | `export` |
| GET | `/logs/reports/time-series` | обязательны `start_time`, `end_time`; `interval` по умолчанию `hour` (`minute`, `hour`, `day`); `export` |
| GET | `/logs/reports/anomalies` | `threshold_multiplier`, `export` |

При `export=csv` или `json` ответ — поток вложения (`Content-Disposition`).

---

## 7. Реалтайм и кэш

- Бэкенд использует **Redis Pub/Sub** (канал из конфигурации) для инвалидации кэша при изменениях данных — **отдельного WebSocket/SSE API для клиента в этом репозитории нет**. Обновление UI делайте по действию пользователя или по опросу при необходимости.

- В `VehicleService` в поле `images` подставляются пути **`/api/v1/model-media/{media_id}/file`**. Загрузка изображений для staff — **`POST /api/v1/model-media/upload`** (см. [раздел 6.6](#66-медиа-моделей--model-media)).

---

## 8. Известные особенности маршрутизации

В FastAPI порядок объявления маршрутов важен. В текущей версии кода:

1. **`GET /vehicles/search`** объявлен **после** **`GET /vehicles/{vehicle_id}`**. Запрос на `/api/v1/vehicles/search` сначала матчится с `/{vehicle_id}`; сегмент `search` не является UUID → **`422`** (ошибка валидации пути), а не поиск.

2. **`GET /dealerships/active`** объявлен **после** **`GET /dealerships/{dealership_id}`**. Сегмент `active` не приводится к `int` → **`422`**, а не список активных дилеров.

Рекомендация фронтенду: для поиска авто использовать **`GET /vehicles`** с query-фильтрами; для активных дилеров — **`GET /dealerships`** с фильтрацией на клиенте по полю `is_active` (или договориться о правке порядка маршрутов на бэкенде). Уточняйте по **`/docs`** на развёрнутом окружении.

---

## 9. Чек-лист интеграции

1. Базовый URL API (например `http://localhost:8000/api/v1`).
2. Логин через **form** (`username` = email, `password`), сохранение `access_token` и `refresh_token`.
3. Исходящие запросы: заголовок **`Authorization: Bearer`** + при `401` — попытка **`POST /auth/refresh`**, при неудаче — повторный логин.
4. Выход: **`POST /auth/logout`** с `refresh_token`.
5. Учёт ролей для скрытия пунктов меню и запросов к admin/employee-only API.
6. Для покупателя: при работе с заказами опираться на автоподстановку `customer_id` в `GET /orders`.
7. Обработка `422` через массив `errors` для отображения ошибок полей форм.

---

*Документ приведён в соответствие с исходным кодом `src/` (роутеры `api/v1/endpoints`, модели запросов/ответов, обработчики исключений). При расхождениях с развёрнутым окружением приоритет у ответов живого сервера и OpenAPI (`/docs`).*
