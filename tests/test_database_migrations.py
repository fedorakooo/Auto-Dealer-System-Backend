from src.infrastructure.database.migrations import load_migrations


def test_baseline_contains_expected_schema() -> None:
    baseline, *later = load_migrations()
    assert baseline.version == 1
    assert [migration.version for migration in later] == list(range(2, len(later) + 2))
    for table in ("users", "vehicles", "orders", "outbox_events", "idempotency_keys"):
        assert f"CREATE TABLE {table} (" in baseline.sql


def test_baseline_contains_backfill_and_integrity_triggers() -> None:
    sql = load_migrations()[0].sql
    for expected in (
        "Initial migration backfill", "trg_vehicle_price_history", "trg_order_status_history",
        "trg_test_drive_status_history", "trg_order_payment_total", "trg_service_order_total",
    ):
        assert expected in sql
