# Интеграция с frontend-репозиторием

Backend и frontend — отдельные GitHub-репозитории. Для локального запуска они должны находиться рядом:

```text
parent-directory/
├── Auto-Dealer-System-Backend/
└── Auto-Dealer-System-Frontend/
```

Из backend-репозитория запустите `docker compose up --build`. Compose собирает UI непосредственно из sibling-репозитория; копия frontend в backend не нужна.

## Контракт API

Источник истины — FastAPI. Экспортируйте версионируемый контракт после изменения маршрутов или DTO:

```bash
poetry run python scripts/export_openapi.py
```

Коммитятся `docs/openapi.json` и связанные backend-изменения. Затем во frontend-репозитории выполните:

```bash
npm run generate:api
```

Скрипт скачивает контракт из ветки `main` backend-репозитория и обновляет `src/services/api/generated`. Для непушенных изменений можно передать URL локального API:

```bash
npm run generate:api -- http://localhost:8000/openapi.json
```

Поэтому порядок публикации изменений контракта: сначала backend, затем frontend.
