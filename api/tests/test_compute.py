"""Tests for compute router — delineation submission and status polling."""

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client() -> TestClient:
    from watershediq.main import app

    return TestClient(app)


VALID_DELINEATE_PAYLOAD = {
    "longitude": -84.5,
    "latitude": 38.0,
    "tile_hrefs": ["https://example.com/dem_tile_1.tif"],
    "resolution_m": 10.0,
    "engine": "pysheds",
}


class TestDelineateEndpoint:
    """Tests for POST /compute/delineate input validation."""

    def test_rejects_missing_coordinates(self, client: TestClient) -> None:
        resp = client.post(
            "/compute/delineate",
            json={"tile_hrefs": ["x.tif"], "resolution_m": 10},
        )
        assert resp.status_code == 422

    def test_rejects_empty_tile_hrefs(self, client: TestClient) -> None:
        payload = {**VALID_DELINEATE_PAYLOAD, "tile_hrefs": []}
        resp = client.post("/compute/delineate", json=payload)
        assert resp.status_code == 422

    def test_rejects_invalid_engine(self, client: TestClient) -> None:
        payload = {**VALID_DELINEATE_PAYLOAD, "engine": "arcgis"}
        resp = client.post("/compute/delineate", json=payload)
        assert resp.status_code == 422

    def test_rejects_out_of_range_longitude(self, client: TestClient) -> None:
        payload = {**VALID_DELINEATE_PAYLOAD, "longitude": 200}
        resp = client.post("/compute/delineate", json=payload)
        assert resp.status_code == 422

    def test_rejects_negative_resolution(self, client: TestClient) -> None:
        payload = {**VALID_DELINEATE_PAYLOAD, "resolution_m": -5}
        resp = client.post("/compute/delineate", json=payload)
        assert resp.status_code == 422


class TestTaskStatusEndpoint:
    """Tests for GET /compute/status/{task_id}."""

    def test_returns_pending_for_unknown_task(self, client: TestClient) -> None:
        resp = client.get("/compute/status/nonexistent-task-id")
        assert resp.status_code == 200
        data = resp.json()
        assert data["task_id"] == "nonexistent-task-id"
        assert data["status"] == "pending"
