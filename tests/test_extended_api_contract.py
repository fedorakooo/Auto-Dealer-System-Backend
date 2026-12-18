from src.main import app


def test_extended_database_routes_are_in_openapi() -> None:
    paths = app.openapi()["paths"]
    required = {
        "/api/v1/models/{model_id}/vehicles/{vehicle_id}/price-history",
        "/api/v1/models/{model_id}/vehicles/{vehicle_id}/status-history",
        "/api/v1/orders/{order_id}/payments",
        "/api/v1/orders/{order_id}/status-history",
        "/api/v1/customers/me/addresses",
        "/api/v1/service/catalog",
        "/api/v1/service/appointments",
        "/api/v1/service/orders",
        "/api/v1/dealerships/{dealership_id}/inventory",
    }
    assert required <= set(paths)


def test_critical_creates_require_idempotency_key() -> None:
    paths = app.openapi()["paths"]
    for path in (
        "/api/v1/orders/{order_id}/payments",
        "/api/v1/service/appointments",
    ):
        parameters = paths[path]["post"]["parameters"]
        idempotency = next(item for item in parameters if item["name"] == "Idempotency-Key")
        assert idempotency["in"] == "header"
        assert idempotency["required"] is True


def test_extended_lists_have_bounded_limits() -> None:
    operation = app.openapi()["paths"]["/api/v1/models/{model_id}/vehicles/{vehicle_id}/price-history"]["get"]
    limit = next(item for item in operation["parameters"] if item["name"] == "limit")
    assert limit["schema"]["maximum"] == 100
