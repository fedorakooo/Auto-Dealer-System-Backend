# Миграции расширенной архитектуры базы данных

## Запуск

При старте API выполняется последовательный migration runner из
`src/infrastructure/database/migrations.py`. Он использует
`db/sql/01-schema.sql` как канонический DDL и хранит состояние в таблице
`schema_migrations`:

1. `legacy_19_table_baseline` — исходное прикладное ядро;
2. `extended_34_table_architecture` — история, платежи, сотрудники, сервис,
   склад, outbox и идемпотентность;
3. `history_backfill_and_integrity_guards` — идемпотентный backfill, триггеры
   истории и проверки конкурентных/финансовых операций.

На уже созданной базе runner сначала распознаёт существующие таблицы и
принимает соответствующую ревизию без повторного `CREATE TABLE`. Отключить
автоматический запуск можно только осознанно через
`POSTGRES_MIGRATE_ON_START=false`.

```bash
docker compose up --build
```

Проверка состояния:

```sql
SELECT version, name, applied_at FROM schema_migrations ORDER BY version;
SELECT count(*) FROM pg_tables
WHERE schemaname = 'public' AND tablename <> 'schema_migrations';
```

Ожидаются ревизии `1`, `2`, `3` и 34 предметные таблицы.

## Backfill и целостность

Ревизия расширения идемпотентно создаёт исходные записи истории цены,
статуса автомобиля, заказа и тест-драйва. Адреса, платежные реквизиты и
сервисные обращения не выдумываются. Справочник работ и учебные запчасти
заполняются детерминированным набором.

Триггеры гарантируют историю изменения цены и статусов, ограничивают сумму
успешных платежей ценой заказа и пересчитывают сумму заказ-наряда. Списание
остатков выполняется через блокировку конкретной складской строки.

## Эксплуатационная проверка

```bash
poetry run pytest -q
poetry run ruff check .
poetry run python scripts/export_openapi.py
poetry run python scripts/load_test.py \
  --requests 1000 --concurrency 25 \
  --output docs/load-test-report.json
```

Нагрузочный скрипт по умолчанию обращается к PostgreSQL health-check и
завершается ошибкой при доле ошибок от 1% либо p95 выше 300 мс. Это локальная
контрольная точка, а не замена длительному тесту на целевом стенде.

Зафиксированные локальные прогоны:

- `docs/load-test-report.json`: 1000 запросов, concurrency 5, p95 145,07 мс,
  53,17 запроса/с, 0% ошибок;
- `docs/load-test-report-high-concurrency.json`: 1000 запросов, concurrency 25,
  p95 1031,08 мс, 44,01 запроса/с, 0% ошибок — профиль показывает ожидание
  соединения и не является рекомендованным режимом для пула из 10 соединений.
