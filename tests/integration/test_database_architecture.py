import asyncio
import os

import asyncpg
import pytest

from src.infrastructure.database.migrations import load_migrations, migrate

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_DB_INTEGRATION") != "1", reason="requires an isolated PostgreSQL database"
)


async def _connect() -> asyncpg.Connection:
    return await asyncpg.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        user=os.getenv("POSTGRES_USER", "postgres"),
        password=os.getenv("POSTGRES_PASSWORD", "postgres"),
        database=os.getenv("POSTGRES_NAME", "postgres"),
    )


async def _reserve(dealership_id: int, part_id: object, quantity: int) -> bool:
    connection = await _connect()
    try:
        async with connection.transaction():
            await connection.fetchrow(
                """
                SELECT part_id FROM dealership_part_inventory
                WHERE dealership_id = $1 AND part_id = $2 FOR UPDATE
                """,
                dealership_id,
                part_id,
            )
            row = await connection.fetchrow(
                """
                UPDATE dealership_part_inventory SET reserved_quantity = reserved_quantity + $3
                WHERE dealership_id = $1 AND part_id = $2
                  AND quantity - reserved_quantity >= $3
                RETURNING reserved_quantity
                """,
                dealership_id,
                part_id,
                quantity,
            )
            return row is not None
    finally:
        await connection.close()


def test_legacy_to_extended_migration_and_concurrent_guards() -> None:
    asyncio.run(_verify_database_architecture())


async def _verify_database_architecture() -> None:
    connection = await _connect()
    try:
        baseline, *later = load_migrations()
        async with connection.transaction():
            await connection.execute(baseline.sql)
            await connection.execute(
                """
                CREATE TABLE schema_migrations (
                    version INTEGER PRIMARY KEY,
                    name VARCHAR(255) NOT NULL,
                    applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
                )
                """
            )
            await connection.execute("INSERT INTO schema_migrations(version, name) VALUES (1, $1)", baseline.name)

        assert (
            await connection.fetchval(
                "SELECT count(*) FROM pg_tables WHERE schemaname = 'public' AND tablename <> 'schema_migrations'"
            )
            == 34
        )
        assert await migrate(connection) == [migration.version for migration in later]
        assert await migrate(connection) == []
        assert (
            await connection.fetchval(
                "SELECT count(*) FROM pg_tables WHERE schemaname = 'public' AND tablename <> 'schema_migrations'"
            )
            == 38
        )

        city_id = await connection.fetchval(
            "INSERT INTO cities(name, country) VALUES ('Integration City', 'PL') RETURNING id"
        )
        dealership_id = await connection.fetchval(
            "INSERT INTO dealerships(name, address, city_id, latitude, longitude) "
            "VALUES ('Integration Dealer', 'Test', $1, 0, 0) RETURNING id",
            city_id,
        )
        user_id = await connection.fetchval(
            """
            INSERT INTO users(first_name, second_name, phone_number, email, hashed_password, role)
            VALUES ('Integration', 'User', '+48000000999', 'integration@example.test', 'x', 'customer')
            RETURNING id
            """
        )
        customer_id = await connection.fetchval("INSERT INTO customers(user_id) VALUES ($1) RETURNING id", user_id)
        body_type_id = await connection.fetchval("INSERT INTO body_types(name) VALUES ('IntegrationBody') RETURNING id")
        engine_id = await connection.fetchval(
            "INSERT INTO engines(name, fuel_type) VALUES ('IntegrationEngine', 'electric') RETURNING id"
        )
        transmission_id = await connection.fetchval(
            """
            INSERT INTO transmissions(name, type, number_of_gears)
            VALUES ('IntegrationTransmission', 'automatic', 1) RETURNING id
            """
        )
        model_id = await connection.fetchval(
            """
            INSERT INTO models(body_type_id, name, production_year_start)
            VALUES ($1, 'IntegrationModel', 2026) RETURNING id
            """,
            body_type_id,
        )
        trim_id = await connection.fetchval(
            "INSERT INTO trims(model_id, name, engine_id, transmission_id) VALUES ($1, 'Base', $2, $3) RETURNING id",
            model_id, engine_id, transmission_id,
        )
        vehicle_id = await connection.fetchval(
            """
            INSERT INTO vehicles(model_id, dealership_id, vin, production_year, exterior_color, price, trim_id)
            VALUES ($1, $2, 'ANT12345678901234', 2026, 'black', 10000, $3) RETURNING id
            """,
            model_id,
            dealership_id,
            trim_id,
        )
        await connection.execute("UPDATE vehicles SET price = 11000 WHERE id = $1", vehicle_id)
        assert (
            await connection.fetchval("SELECT count(*) FROM vehicle_price_history WHERE vehicle_id = $1", vehicle_id)
            == 2
        )

        order_id = await connection.fetchval(
            """
            INSERT INTO orders(customer_id, vehicle_id, dealership_id, final_price)
            VALUES ($1, $2, $3, 11000) RETURNING id
            """,
            customer_id,
            vehicle_id,
            dealership_id,
        )
        await connection.execute("UPDATE orders SET status = 'processing' WHERE id = $1", order_id)
        assert await connection.fetchval("SELECT count(*) FROM order_status_history WHERE order_id = $1", order_id) == 2
        await connection.execute(
            """
            INSERT INTO order_payments(order_id, amount, method, status)
            VALUES ($1, 6000, 'bank_card', 'paid')
            """,
            order_id,
        )
        with pytest.raises(asyncpg.RaiseError):
            await connection.execute(
                """
                INSERT INTO order_payments(order_id, amount, method, status)
                VALUES ($1, 6000, 'cash', 'paid')
                """,
                order_id,
            )

        part_id = await connection.fetchval("SELECT id FROM spare_parts ORDER BY sku LIMIT 1")
        await connection.execute(
            """
            INSERT INTO dealership_part_inventory(dealership_id, part_id, quantity, reorder_level)
            VALUES ($1, $2, 10, 3)
            """,
            dealership_id,
            part_id,
        )
        reservations = await asyncio.gather(_reserve(dealership_id, part_id, 7), _reserve(dealership_id, part_id, 7))
        assert reservations.count(True) == 1
    finally:
        await connection.close()
