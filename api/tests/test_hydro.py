"""Tests for hydro-engine service layer — HUC validation, level detection, parent resolution,
and DB-dependent endpoint error paths.
"""

import pytest
from fastapi.testclient import TestClient

from watershediq.hydro.service import huc_level, parent_huc, validate_huc


# ── Unit tests: validate_huc ────────────────────────────────────────


class TestValidateHuc:
    """Tests for the validate_huc service function."""

    @pytest.mark.parametrize(
        ("huc", "expected_level"),
        [
            ("05", 2),
            ("0510", 4),
            ("051002", 6),
            ("05100205", 8),
            ("0510020501", 10),
            ("051002050103", 12),
        ],
    )
    def test_valid_huc_codes(self, huc: str, expected_level: int) -> None:
        valid, level, error = validate_huc(huc)
        assert valid is True
        assert level == expected_level
        assert error is None

    def test_leading_zeros_preserved(self) -> None:
        """HUC '01' (New England region) must be valid — leading zeros are significant."""
        valid, level, error = validate_huc("01")
        assert valid is True
        assert level == 2

    @pytest.mark.parametrize(
        ("huc", "expected_error_fragment"),
        [
            ("", "empty"),
            ("5", "2, 4, 6, 8, 10, or 12"),
            ("051", "2, 4, 6, 8, 10, or 12"),
            ("0510020", "2, 4, 6, 8, 10, or 12"),
            ("05100205011", "2, 4, 6, 8, 10, or 12"),
            ("0510020501031", "2, 4, 6, 8, 10, or 12"),
        ],
    )
    def test_invalid_length(self, huc: str, expected_error_fragment: str) -> None:
        valid, level, error = validate_huc(huc)
        assert valid is False
        assert level is None
        assert error is not None
        assert expected_error_fragment in error

    @pytest.mark.parametrize(
        "huc",
        ["AB", "05AB", "05-100", "05.10", "05 10", "O510"],
    )
    def test_non_numeric_characters(self, huc: str) -> None:
        valid, level, error = validate_huc(huc)
        assert valid is False
        assert level is None
        assert "digits" in error  # type: ignore[operator]


# ── Unit tests: huc_level ───────────────────────────────────────────


class TestHucLevel:
    """Tests for the huc_level service function."""

    @pytest.mark.parametrize(
        ("huc", "expected"),
        [
            ("05", 2),
            ("0510", 4),
            ("051002", 6),
            ("05100205", 8),
            ("0510020501", 10),
            ("051002050103", 12),
        ],
    )
    def test_returns_correct_level(self, huc: str, expected: int) -> None:
        assert huc_level(huc) == expected

    def test_raises_on_invalid(self) -> None:
        with pytest.raises(ValueError, match="digits"):
            huc_level("ABCD")

    def test_raises_on_wrong_length(self) -> None:
        with pytest.raises(ValueError, match="2, 4, 6, 8, 10, or 12"):
            huc_level("051")

    def test_raises_on_empty(self) -> None:
        with pytest.raises(ValueError, match="empty"):
            huc_level("")


# ── Unit tests: parent_huc ──────────────────────────────────────────


class TestParentHuc:
    """Tests for the parent_huc service function."""

    def test_huc12_to_huc8(self) -> None:
        assert parent_huc("051002050103", 8) == "05100205"

    def test_huc12_to_huc2(self) -> None:
        assert parent_huc("051002050103", 2) == "05"

    def test_huc8_to_huc4(self) -> None:
        assert parent_huc("05100205", 4) == "0510"

    def test_huc8_to_huc6(self) -> None:
        assert parent_huc("05100205", 6) == "051002"

    def test_huc10_to_huc8(self) -> None:
        assert parent_huc("0510020501", 8) == "05100205"

    def test_preserves_leading_zeros(self) -> None:
        assert parent_huc("0104", 2) == "01"

    def test_raises_on_same_level(self) -> None:
        with pytest.raises(ValueError, match="coarser"):
            parent_huc("05100205", 8)

    def test_raises_on_finer_level(self) -> None:
        with pytest.raises(ValueError, match="coarser"):
            parent_huc("0510", 6)

    def test_raises_on_invalid_target_level(self) -> None:
        with pytest.raises(ValueError, match="Target level"):
            parent_huc("05100205", 5)

    def test_raises_on_invalid_huc(self) -> None:
        with pytest.raises(ValueError, match="digits"):
            parent_huc("ABCD", 2)


# ── Integration tests: router endpoints (no DB) ─────────────────────


@pytest.fixture()
def client() -> TestClient:
    from watershediq.main import app

    return TestClient(app)


class TestHucValidateEndpoint:
    """Integration tests for POST /hydro/huc/validate."""

    def test_validate_multiple(self, client: TestClient) -> None:
        resp = client.post(
            "/hydro/huc/validate",
            json={"huc_codes": ["05", "ABCD", "051002050103"]},
        )
        assert resp.status_code == 200
        data = resp.json()
        results = data["results"]
        assert len(results) == 3
        assert results[0]["valid"] is True
        assert results[0]["level"] == 2
        assert results[1]["valid"] is False
        assert results[2]["valid"] is True
        assert results[2]["level"] == 12


class TestHucLevelEndpoint:
    """Integration tests for GET /hydro/huc/level."""

    def test_valid(self, client: TestClient) -> None:
        resp = client.get("/hydro/huc/level", params={"huc": "05100205"})
        assert resp.status_code == 200
        assert resp.json() == {"level": 8}

    def test_invalid(self, client: TestClient) -> None:
        resp = client.get("/hydro/huc/level", params={"huc": "ABC"})
        assert resp.status_code == 422


class TestHucParentEndpoint:
    """Integration tests for GET /hydro/huc/parent."""

    def test_valid(self, client: TestClient) -> None:
        resp = client.get("/hydro/huc/parent", params={"huc": "051002050103", "target_level": 8})
        assert resp.status_code == 200
        assert resp.json() == {"parent_huc": "05100205"}

    def test_same_level(self, client: TestClient) -> None:
        resp = client.get("/hydro/huc/parent", params={"huc": "0510", "target_level": 4})
        assert resp.status_code == 422


# ── Endpoint error-path tests (DB-dependent routes, no DB needed for errors) ──


class TestWatershedEndpoint:
    """Tests for GET /hydro/watershed error paths."""

    def test_requires_comid_or_huc(self, client: TestClient) -> None:
        resp = client.get("/hydro/watershed")
        assert resp.status_code == 422

    def test_rejects_invalid_huc(self, client: TestClient) -> None:
        resp = client.get("/hydro/watershed", params={"huc": "INVALID"})
        assert resp.status_code == 422


class TestSnapEndpoint:
    """Tests for POST /hydro/snap input validation."""

    def test_rejects_missing_point(self, client: TestClient) -> None:
        resp = client.post("/hydro/snap", json={})
        assert resp.status_code == 422

    def test_rejects_invalid_radius(self, client: TestClient) -> None:
        resp = client.post(
            "/hydro/snap",
            json={
                "point": {
                    "type": "Feature",
                    "geometry": {"type": "Point", "coordinates": [-84.5, 38.0]},
                    "properties": {},
                },
                "search_radius_m": -10,
            },
        )
        assert resp.status_code == 422


class TestOverlayEndpoint:
    """Tests for POST /hydro/overlay input validation."""

    def test_rejects_missing_features(self, client: TestClient) -> None:
        resp = client.post("/hydro/overlay", json={})
        assert resp.status_code == 422
