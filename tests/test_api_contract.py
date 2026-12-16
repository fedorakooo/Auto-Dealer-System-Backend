from datetime import datetime
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from starlette.routing import Match

from src.api.dependencies.services import get_city_service
from src.api.security import get_current_user
from src.domain.entities.user import User
from src.domain.value_objects.user_role import UserRole
from src.main import app


@pytest.fixture
def client() -> TestClient:
    app.dependency_overrides.clear()
    yield TestClient(app)
    app.dependency_overrides.clear()


def matching_route(path: str, method: str = "GET") -> str | None:
    scope = {"type": "http", "path": path, "method": method}
    for route in app.router.routes:
        if route.matches(scope)[0] == Match.FULL:
            return route.path
    return None


def test_openapi_contract_is_exported() -> None:
    spec = app.openapi()

    assert spec["openapi"].startswith("3.")
    assert "/api/v1/health" in spec["paths"]
    assert "/api/v1/vehicles/search" in spec["paths"]


def test_static_routes_do_not_match_dynamic_id_routes() -> None:
    identifier = "00000000-0000-0000-0000-000000000001"
    expected_routes = {
        "/api/v1/dealerships/active": "/api/v1/dealerships/active",
        "/api/v1/vehicles/search": "/api/v1/vehicles/search",
        "/api/v1/vehicles/dealership/1": "/api/v1/vehicles/dealership/{dealership_id}",
        f"/api/v1/orders/customer/{identifier}": "/api/v1/orders/customer/{customer_id}",
        f"/api/v1/custom-orders/customer/{identifier}": "/api/v1/custom-orders/customer/{customer_id}",
        f"/api/v1/customers/user/{identifier}": "/api/v1/customers/user/{user_id}",
        f"/api/v1/reviews/model/{identifier}": "/api/v1/reviews/model/{model_id}",
        f"/api/v1/test-drives/customer/{identifier}": "/api/v1/test-drives/customer/{customer_id}",
        f"/api/v1/features/model/{identifier}": "/api/v1/features/model/{model_id}",
    }

    for request_path, route_path in expected_routes.items():
        assert matching_route(request_path) == route_path


def test_public_health_endpoint(client: TestClient) -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_protected_endpoint_rejects_unauthenticated_request(client: TestClient) -> None:
    async def unauthenticated_user() -> User:
        raise HTTPException(status_code=401, detail="Not authenticated")

    app.dependency_overrides[get_current_user] = unauthenticated_user

    response = client.get(f"/api/v1/orders/customer/{uuid4()}")

    assert response.status_code == 401


def test_rbac_rejects_customer_from_staff_endpoint(client: TestClient) -> None:
    async def customer_user() -> User:
        return User(
            id=uuid4(),
            first_name="Customer",
            second_name="Test",
            phone_number="+375290000000",
            email="customer@example.com",
            hashed_password="not-used",
            role=UserRole.CUSTOMER,
            is_active=True,
            created_at=datetime.now(),
        )

    app.dependency_overrides[get_current_user] = customer_user
    app.dependency_overrides[get_city_service] = lambda: object()

    response = client.post("/api/v1/cities", json={"name": "Minsk", "country": "Belarus"})

    assert response.status_code == 403
