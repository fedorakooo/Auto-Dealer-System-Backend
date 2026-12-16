# Auto Dealer System Backend — план завершения / Completion Plan

Документ дополняет план миграции базы данных и описывает завершение backend как готовой к демонстрации и защите части проекта.

This document complements the database migration plan and describes how to complete the backend as a demonstrable, defense-ready part of the project.

---

# Русская версия

## 1. Итоговая цель

Backend считается завершённым, когда он:

- воспроизводимо запускается с чистого состояния;
- управляет целевой PostgreSQL-схемой из 34 таблиц через версионированные миграции;
- реализует основные клиентские, торговые и сервисные сценарии;
- безопасно работает с конкурентными запросами, транзакциями и повторными вызовами;
- имеет стабильный OpenAPI-контракт;
- покрыт unit-, integration-, contract- и нагрузочными тестами;
- предоставляет проверяемые материалы для пояснительной записки и защиты.

## 2. Текущая точка

Уже присутствуют FastAPI, `asyncpg`, Repository, Unit of Work, PostgreSQL, Redis, MongoDB, S3-совместимое хранилище, JWT-аутентификация, RBAC, OpenAPI и основные API для пользователей, каталога, автомобилей, заказов, тест-драйвов, отзывов и избранного.

Целевая DDL содержит 34 таблицы, однако новые контуры ещё не полностью подключены к доменному, прикладному и API-слоям. Автоматические тесты пока сосредоточены преимущественно на API-контракте.

## 3. Приоритеты

- **P0 — обязательное завершение:** воспроизводимый запуск, миграции, целостность данных, основные API, безопасность, integration-тесты.
- **P1 — полноценная демонстрация:** сервисный контур, платежи, склад, история, идемпотентность, нагрузочные проверки.
- **P2 — усиление проекта:** outbox worker, расширенная наблюдаемость, дополнительные отчёты и оптимизация.

## 4. План реализации

### BE-01. Стабилизировать локальный запуск — P0

**Работы**

- отделить DDL и начальные данные от демонстрационных SQL-запросов;
- устранить ошибку `03-dealership.sql`, прерывающую чистую инициализацию;
- проверить health-check PostgreSQL, Redis, MongoDB и S3;
- обеспечить запуск `docker compose up --build` из документированного состояния;
- исключить секреты и приватные ключи из распространяемого набора проекта.

**Готово, когда**

- новый разработчик запускает систему по README без ручного исправления базы;
- `/health` подтверждает состояние обязательных зависимостей;
- повторный запуск не повреждает данные.

### BE-02. Ввести версионированные миграции — P0

**Работы**

- подключить Alembic либо последовательные контролируемые SQL-миграции;
- зафиксировать базовую ревизию старой схемы;
- оформить переход с 19 до 34 таблиц отдельной ревизией;
- добавить идемпотентный backfill истории цен, статусов и существующих записей;
- проверять миграции с пустой базы и с предыдущей ревизии.

**Готово, когда**

- обновление существующей базы не требует удаления Docker volume;
- версия схемы определяется однозначно;
- все PK, FK, UNIQUE, CHECK, enum-типы и индексы присутствуют после обновления.

### BE-03. Завершить доменную модель и слой данных — P0

**Работы**

- добавить сущности и value objects для сотрудников, адресов, истории, платежей, сервиса и запчастей;
- определить интерфейсы репозиториев в domain-слое;
- реализовать `asyncpg`-репозитории в infrastructure-слое;
- подключить репозитории к Unit of Work;
- добавить явные мапперы между записями БД, domain и DTO;
- не передавать `asyncpg.Record` за границы infrastructure.

**Готово, когда**

- каждая новая таблица имеет владельца и прикладной сценарий;
- транзакционные операции выполняются через Unit of Work;
- SQL остаётся параметризованным.

### BE-04. Реализовать историю изменений — P0

**Работы**

- записывать `vehicle_price_history` при изменении цены;
- записывать `vehicle_status_history` при изменении состояния автомобиля;
- записывать `order_status_history` и `test_drive_status_history` при каждом переходе;
- выполнять изменение основной записи и истории одной транзакцией;
- добавить API чтения хронологии с пагинацией.

**Готово, когда**

- история не расходится с текущим состоянием;
- rollback удаляет и основное изменение, и запись истории;
- глубокие списки используют keyset pagination.

### BE-05. Реализовать платежи — P1

**Работы**

- добавить создание, чтение и возврат платежа;
- определить правила частичной оплаты, переплаты и возврата;
- связать успешную оплату с допустимым переходом заказа;
- запретить повтор финансовой операции через уникальные ограничения и идемпотентность;
- не хранить реквизиты банковских карт.

**Готово, когда**

- два одинаковых запроса не создают два платежа;
- платёж и изменение заказа атомарны;
- журнал не содержит платёжных секретов.

### BE-06. Реализовать сервисный контур — P1

**Работы**

- добавить каталог сервисных работ;
- реализовать запись клиента в сервис;
- создавать заказ-наряд из подтверждённой записи;
- назначать сотрудника дилерского центра;
- управлять строками работ и итоговой стоимостью;
- реализовать допустимые переходы статусов заказ-наряда.

**Готово, когда**

- проходит сценарий `запись → подтверждение → заказ-наряд → выполнение → закрытие`;
- недопустимый переход возвращает доменную ошибку;
- сотрудник не управляет чужим дилерским центром без соответствующей роли.

### BE-07. Реализовать склад запчастей — P1

**Работы**

- добавить каталог запчастей и остатки по дилерским центрам;
- реализовать приход, резервирование, списание и отмену резерва;
- применять `SELECT ... FOR UPDATE` для конкурентного изменения остатка;
- контролировать `quantity`, `reserved_quantity` и `reorder_level`;
- предоставить отчёт по дефицитным позициям.

**Готово, когда**

- остаток не становится отрицательным;
- параллельные запросы не резервируют одну единицу дважды;
- все изменения склада трассируются до бизнес-операции.

### BE-08. Подключить идемпотентность и transactional outbox — P1/P2

**Работы**

- применять `idempotency_keys` для платежей, заказов и сервисных записей;
- проверять соответствие ключа хешу запроса;
- сохранять outbox-событие в транзакции бизнес-операции;
- реализовать worker с backoff, лимитом попыток и статусом `failed`;
- определить политику очистки опубликованных событий и просроченных ключей.

**Готово, когда**

- повтор запроса возвращает сохранённый результат;
- commit бизнес-операции невозможен без соответствующего outbox-события;
- необработанные события видимы оператору.

### BE-09. Завершить API и RBAC — P0

**Работы**

- добавить endpoints новых контуров;
- разделить права customer, employee и admin;
- ограничить `limit` и валидировать фильтры;
- вернуть единый формат ошибок;
- исключить внутренние и чувствительные поля из DTO;
- обновлять `docs/openapi.json` и frontend-клиент из одного контракта.

**Готово, когда**

- OpenAPI соответствует фактическим маршрутам;
- contract-тест обнаруживает несовместимое изменение;
- запрещённые действия возвращают 401/403, а не скрытые 500.

### BE-10. Настроить производительность и нагрузку — P1

**Работы**

- вынести параметры пула и таймауты в конфигурацию;
- добавить таймаут ожидания соединения и `command_timeout`;
- проверить основные запросы через `EXPLAIN (ANALYZE, BUFFERS)`;
- устранить N+1 и неограниченные выборки;
- определить безопасную стратегию Redis-кэширования;
- провести смешанный нагрузочный тест чтения и записи.

**Готово, когда**

- чтение имеет p95 ≤ 300 мс, запись — p95 ≤ 500 мс на контрольном стенде;
- технические ошибки составляют менее 1%;
- устойчивое использование пула не превышает 80%;
- нет утечек соединений, двойных платежей и отрицательных остатков.

### BE-11. Расширить автоматические тесты — P0

**Минимальный набор**

- unit-тесты доменных переходов и расчётов;
- repository integration-тесты на реальном PostgreSQL;
- тесты commit/rollback Unit of Work;
- тесты миграций и backfill;
- API contract и RBAC-тесты;
- конкурентные тесты платежей, склада и резервирования автомобиля;
- тест идемпотентного повтора;
- тест outbox retry;
- health-check и smoke-тест полного Compose-стека.

**Готово, когда**

- тесты воспроизводимы локально и в CI;
- критические сценарии не зависят только от моков;
- исправленная ошибка получает регрессионный тест.

### BE-12. Завершить документацию и материалы защиты — P0

**Работы**

- актуализировать README и команды запуска;
- описать архитектурные слои и границы хранилищ;
- включить A3-схему, логическую ER-схему и дополнительные диаграммы;
- описать транзакции, индексы, кэш, пул и регулирование нагрузки;
- подготовить коллекцию демонстрационных запросов;
- сохранить результаты тестов, `EXPLAIN` и нагрузки.

**Готово, когда**

- все утверждения записки подтверждаются кодом или измерением;
- демонстрация выполняется по одному сценарию без ручного исправления данных.

## 5. Рекомендуемый порядок

`BE-01 → BE-02 → BE-03 → BE-04 → BE-09 → BE-11 → BE-05/BE-06/BE-07 → BE-08 → BE-10 → BE-12`

Платежи, сервис и склад можно разрабатывать параллельно только после стабилизации миграций и общих правил Unit of Work.

## 6. Команды итоговой проверки

```bash
poetry run ruff check src tests scripts
poetry run black --check src tests scripts
poetry run mypy src
poetry run pytest -q
docker compose config --quiet
docker compose up --build
poetry run python scripts/export_openapi.py
poetry run python scripts/generate_db_diagrams.py
```

Дополнительно выполняются API smoke-тесты, миграция с предыдущей ревизии и нагрузочный сценарий. Успешный `docker compose config` сам по себе не подтверждает работоспособность runtime.

## 7. Backend Definition of Done

- [ ] Чистый и повторный запуск Compose проходят без ручных действий.
- [ ] Миграции обновляют существующую базу до 34 таблиц без потери данных.
- [ ] Все новые контуры доступны через domain/application/infrastructure/API.
- [ ] Критические операции транзакционны и идемпотентны.
- [ ] RBAC и обработка ошибок проверены тестами.
- [ ] OpenAPI актуален и совместим с frontend-клиентом.
- [ ] Unit-, integration-, contract-, concurrency- и smoke-тесты проходят.
- [ ] Параметры пула и таймаутов конфигурируются.
- [ ] Нагрузочные критерии измерены и сохранены.
- [ ] Документация и материалы защиты соответствуют реализации.

---

# English version

## 1. Final objective

The backend is complete when it:

- starts reproducibly from a clean environment;
- manages the 34-table PostgreSQL target schema through versioned migrations;
- implements the core customer, sales, and after-sales workflows;
- handles transactions, concurrency, and request retries safely;
- exposes a stable OpenAPI contract;
- is covered by unit, integration, contract, and load tests;
- provides verifiable evidence for the coursework report and defense.

## 2. Current position

The project already contains FastAPI, `asyncpg`, Repository and Unit of Work patterns, PostgreSQL, Redis, MongoDB, S3-compatible storage, JWT authentication, RBAC, OpenAPI, and core APIs for users, catalog data, vehicles, orders, test drives, reviews, and favorites.

The target DDL contains 34 tables, but the new domains are not yet fully connected to the domain, application, infrastructure, and API layers. Automated testing is currently concentrated mainly on the API contract.

## 3. Priorities

- **P0 — required completion:** reproducible startup, migrations, data integrity, core APIs, security, and integration tests.
- **P1 — complete demonstration:** service operations, payments, inventory, history, idempotency, and load verification.
- **P2 — project strengthening:** outbox worker, richer observability, additional reports, and optimization.

## 4. Implementation plan

### BE-01. Stabilize local startup — P0

- Separate DDL and seed data from demonstration SQL.
- Fix the `03-dealership.sql` failure during clean initialization.
- Verify PostgreSQL, Redis, MongoDB, and S3 health checks.
- Make `docker compose up --build` work from the documented state.
- Remove secrets and private keys from the distributable project set.

**Done when:** a new developer can follow the README, `/health` verifies mandatory dependencies, and repeated startup does not corrupt data.

### BE-02. Introduce versioned migrations — P0

- Add Alembic or controlled sequential SQL migrations.
- Record the legacy schema as the baseline revision.
- Create a separate 19-to-34-table expansion revision.
- Add idempotent backfill for histories and existing records.
- Test both empty-database creation and upgrade from the previous revision.

**Done when:** an existing database upgrades without deleting its volume, the schema version is explicit, and all constraints, enums, and indexes are present.

### BE-03. Complete the domain model and data layer — P0

- Add entities and value objects for employees, addresses, histories, payments, service operations, and parts.
- Define domain repository interfaces and `asyncpg` implementations.
- Register the repositories in Unit of Work.
- Add explicit database-to-domain-to-DTO mappers.
- Keep `asyncpg.Record` inside the infrastructure boundary.

**Done when:** every new table has an owner and use case, transactional operations use Unit of Work, and SQL remains parameterized.

### BE-04. Implement change history — P0

- Record vehicle price and status history.
- Record every order and test-drive status transition.
- Persist the main change and history entry in one transaction.
- Expose paginated history APIs using keyset pagination for large timelines.

**Done when:** history matches current state and rollback removes both the main change and its history entry.

### BE-05. Implement payments — P1

- Add payment creation, retrieval, and refund operations.
- Define partial-payment, overpayment, and refund rules.
- Couple successful payment to a valid order transition.
- Prevent duplicates with constraints and idempotency.
- Never store bank-card credentials.

**Done when:** duplicate requests cannot create duplicate payments, payment and order updates are atomic, and logs contain no payment secrets.

### BE-06. Implement the service domain — P1

- Add the service catalog and customer appointments.
- Convert confirmed appointments into service orders.
- Assign dealership employees and manage work items and totals.
- Enforce valid service-order status transitions.

**Done when:** the `appointment → confirmation → service order → completion → closure` flow passes end to end and authorization boundaries are enforced.

### BE-07. Implement parts inventory — P1

- Add parts catalog and per-dealership stock.
- Implement receipt, reservation, consumption, and reservation cancellation.
- Use row-level locking for concurrent stock changes.
- Enforce quantity and reorder constraints.
- Expose a low-stock report.

**Done when:** stock never becomes negative and concurrent requests cannot reserve the same unit twice.

### BE-08. Enable idempotency and transactional outbox — P1/P2

- Use `idempotency_keys` for payments, orders, and service appointments.
- Validate key reuse against the request hash.
- Write outbox events in the business transaction.
- Implement a worker with backoff, attempt limits, and a terminal failed state.
- Define retention for published events and expired keys.

**Done when:** retries return the stored result, committed operations have their event, and failed events are operationally visible.

### BE-09. Complete API and RBAC — P0

- Add endpoints for the new domains.
- Separate customer, employee, and administrator permissions.
- Validate filters and cap pagination limits.
- Standardize error responses.
- Keep internal and sensitive fields out of DTOs.
- Regenerate `docs/openapi.json` and the frontend client from one contract.

**Done when:** OpenAPI matches runtime routes, contract tests detect breaking changes, and forbidden operations return 401/403 instead of hidden 500 errors.

### BE-10. Tune performance and load behavior — P1

- Move pool parameters and timeouts into configuration.
- Add pool-acquisition and query-command timeouts.
- inspect critical queries with `EXPLAIN (ANALYZE, BUFFERS)`.
- Remove N+1 and unbounded reads.
- Define a safe Redis caching policy.
- Run a mixed read/write load profile.

**Done when:** on the reference environment read p95 is ≤300 ms, write p95 is ≤500 ms, technical errors are below 1%, sustained pool use is below 80%, and no connection leaks or duplicate financial/stock operations occur.

### BE-11. Expand automated testing — P0

- Unit-test domain transitions and calculations.
- Integration-test repositories against PostgreSQL.
- Test Unit of Work commit and rollback.
- Test migrations and backfill.
- Cover API contracts and RBAC.
- Add concurrency, idempotency, outbox retry, health, and full-stack smoke tests.

**Done when:** tests are reproducible locally and in CI, critical flows are not mock-only, and each corrected defect has a regression test.

### BE-12. Complete documentation and defense evidence — P0

- Update README and startup commands.
- Document architecture boundaries and storage responsibilities.
- Include the A3 schema and supporting diagrams.
- Explain transactions, indexes, cache, pool sizing, and load regulation.
- Prepare demonstration requests and retain test, query-plan, and load evidence.

**Done when:** every report claim is backed by code or measurement and the demo runs without manual data repair.

## 5. Recommended order

`BE-01 → BE-02 → BE-03 → BE-04 → BE-09 → BE-11 → BE-05/BE-06/BE-07 → BE-08 → BE-10 → BE-12`

Payments, service operations, and inventory may proceed in parallel only after migrations and shared Unit of Work rules are stable.

## 6. Final verification commands

```bash
poetry run ruff check src tests scripts
poetry run black --check src tests scripts
poetry run mypy src
poetry run pytest -q
docker compose config --quiet
docker compose up --build
poetry run python scripts/export_openapi.py
poetry run python scripts/generate_db_diagrams.py
```

API smoke tests, upgrade-from-previous-revision tests, and the load profile are also required. A successful Compose configuration parse does not prove runtime correctness.

## 7. Backend Definition of Done

- [ ] Clean and repeated Compose startup work without manual intervention.
- [ ] Migrations upgrade an existing database to 34 tables without data loss.
- [ ] Every new domain is connected through domain/application/infrastructure/API layers.
- [ ] Critical operations are transactional and idempotent.
- [ ] RBAC and error handling are tested.
- [ ] OpenAPI is current and compatible with the frontend client.
- [ ] Unit, integration, contract, concurrency, and smoke tests pass.
- [ ] Pool sizing and timeouts are configurable.
- [ ] Load criteria are measured and retained.
- [ ] Documentation and defense materials match the implementation.
