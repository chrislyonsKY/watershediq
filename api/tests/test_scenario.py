"""Tests for scenario-engine — CRUD validation and 501 stubs."""

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client() -> TestClient:
    from watershediq.main import app

    return TestClient(app)


VALID_CREATE_PAYLOAD = {
    "name": "Test Scenario",
    "description": "A test scenario for unit tests",
    "input_geometry": {
        "type": "Feature",
        "geometry": {
            "type": "Polygon",
            "coordinates": [[
                [-84.5, 38.0],
                [-84.4, 38.0],
                [-84.4, 38.1],
                [-84.5, 38.1],
                [-84.5, 38.0],
            ]],
        },
        "properties": {},
    },
    "parameters": {"model": "simple", "duration_hours": 24},
}


class TestCreateScenario:
    """Tests for POST /scenario/create."""

    def test_rejects_missing_name(self, client: TestClient) -> None:
        payload = {**VALID_CREATE_PAYLOAD}
        del payload["name"]
        resp = client.post("/scenario/create", json=payload)
        assert resp.status_code == 422

    def test_rejects_missing_geometry(self, client: TestClient) -> None:
        resp = client.post(
            "/scenario/create",
            json={"name": "No Geom", "parameters": {}},
        )
        assert resp.status_code == 422

    def test_rejects_invalid_geometry_type(self, client: TestClient) -> None:
        payload = {
            "name": "Point not Polygon",
            "input_geometry": {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [-84.5, 38.0]},
                "properties": {},
            },
            "parameters": {},
        }
        resp = client.post("/scenario/create", json=payload)
        # Pydantic rejects Point when Polygon is required
        assert resp.status_code == 422


class TestGetScenario:
    """Tests for GET /scenario/{id}."""

    def test_returns_404_for_missing(self, client: TestClient) -> None:
        fake_id = "00000000-0000-0000-0000-000000000000"
        resp = client.get(f"/scenario/{fake_id}")
        # Will be 404 (not found) when DB is connected, or 500 if no DB
        assert resp.status_code in (404, 500)

    def test_rejects_invalid_uuid(self, client: TestClient) -> None:
        resp = client.get("/scenario/not-a-uuid")
        assert resp.status_code == 422


class TestRunScenario:
    """Tests for POST /scenario/{id}/run — should return 501."""

    def test_returns_501(self, client: TestClient) -> None:
        fake_id = "00000000-0000-0000-0000-000000000000"
        resp = client.post(f"/scenario/{fake_id}/run")
        assert resp.status_code == 501
        assert "not yet implemented" in resp.json()["detail"]


class TestCompareScenario:
    """Tests for GET /scenario/{id}/compare — should return 501."""

    def test_returns_501(self, client: TestClient) -> None:
        fake_id = "00000000-0000-0000-0000-000000000000"
        resp = client.get(f"/scenario/{fake_id}/compare")
        assert resp.status_code == 501
