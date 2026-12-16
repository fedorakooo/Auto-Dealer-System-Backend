from src.infrastructure.database.migrations import EXTENDED_OBJECTS, load_migrations


def _created_tables(statements: tuple[str, ...]) -> set[str]:
    result: set[str] = set()
    for statement in statements:
        if "CREATE TABLE " in statement:
            result.add(statement.split("CREATE TABLE ", 1)[1].split(maxsplit=1)[0])
    return result


def test_migrations_split_legacy_and_extended_schema() -> None:
    baseline, extension, operational = load_migrations()

    baseline_tables = _created_tables(baseline.statements)
    extension_tables = _created_tables(extension.statements)

    assert baseline.version == 1
    assert extension.version == 2
    assert operational.version == 3
    assert len(baseline_tables) == 19
    assert len(extension_tables) == 15
    assert baseline_tables.isdisjoint(extension_tables)
    assert "users" in baseline_tables
    assert {"outbox_events", "idempotency_keys"} <= extension_tables
    assert extension_tables <= EXTENDED_OBJECTS


def test_extension_contains_backfill_and_integrity_triggers() -> None:
    _, _, operational = load_migrations()
    sql = "\n".join(operational.statements)

    assert "Initial migration backfill" in sql
    assert "trg_vehicle_price_history" in sql
    assert "trg_order_status_history" in sql
    assert "trg_test_drive_status_history" in sql
    assert "trg_order_payment_total" in sql
    assert "trg_service_order_total" in sql
