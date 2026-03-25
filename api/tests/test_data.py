"""Tests for data-broker — NLDI client parsing, USGS client parsing, STAC/STORET parsing, router validation."""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from watershediq.data.nldi_client import parse_flowline_feature
from watershediq.data.stac_client import select_best_resolution
from watershediq.data.storet_client import _parse_wqx_results
from watershediq.data.usgs_client import _parse_iv_response


# ── Unit tests: NLDI feature parsing ────────────────────────────────


class TestParseFlowlineFeature:
    """Tests for nldi_client.parse_flowline_feature."""

    def test_parses_standard_feature(self) -> None:
        feature = {
            "type": "Feature",
            "geometry": {
                "type": "LineString",
                "coordinates": [[-84.5, 38.0], [-84.6, 38.1]],
            },
            "properties": {
                "comid": "13293456",
                "gnis_name": "Elkhorn Creek",
                "streamorde": 4,
                "lengthkm": 12.345,
                "reachcode": "0510020103",
            },
        }
        result = parse_flowline_feature(feature, "05100201")
        assert result["comid"] == 13293456
        assert result["huc8"] == "05100201"
        assert result["stream_name"] == "Elkhorn Creek"
        assert result["stream_order"] == 4
        assert result["lengthkm"] == 12.345

    def test_handles_nhdplus_comid_key(self) -> None:
        feature = {
            "type": "Feature",
            "geometry": {"type": "LineString", "coordinates": [[-84.5, 38.0]]},
            "properties": {"nhdplus_comid": "9999"},
        }
        result = parse_flowline_feature(feature, "05100201")
        assert result["comid"] == 9999

    def test_handles_missing_properties(self) -> None:
        feature = {
            "type": "Feature",
            "geometry": {"type": "LineString", "coordinates": []},
            "properties": {"comid": "100"},
        }
        result = parse_flowline_feature(feature, "05100201")
        assert result["comid"] == 100
        assert result["stream_name"] is None
        assert result["stream_order"] is None
        assert result["lengthkm"] is None

    def test_defaults_comid_zero_when_missing(self) -> None:
        feature = {
            "type": "Feature",
            "geometry": {"type": "LineString", "coordinates": []},
            "properties": {},
        }
        result = parse_flowline_feature(feature, "05100201")
        assert result["comid"] == 0


# ── Unit tests: USGS IV response parsing ────────────────────────────


class TestParseIVResponse:
    """Tests for usgs_client._parse_iv_response."""

    def _make_time_series(
        self,
        site_no: str,
        site_name: str,
        var_code: str,
        value: str,
        lat: float = 38.0,
        lon: float = -84.5,
    ) -> dict:
        return {
            "sourceInfo": {
                "siteCode": [{"value": site_no}],
                "siteName": site_name,
                "geoLocation": {
                    "geogLocation": {"latitude": lat, "longitude": lon}
                },
            },
            "variable": {"variableCode": [{"value": var_code}]},
            "values": [
                {
                    "value": [
                        {"value": value, "dateTime": "2026-03-25T12:00:00Z"}
                    ]
                }
            ],
        }

    def test_parses_discharge(self) -> None:
        data = {
            "value": {
                "timeSeries": [
                    self._make_time_series("03287500", "Elkhorn Creek", "00060", "150.0")
                ]
            }
        }
        result = _parse_iv_response(data)
        assert len(result) == 1
        assert result[0]["site_no"] == "03287500"
        assert result[0]["discharge_cfs"] == 150.0
        assert result[0]["gage_height_ft"] is None

    def test_combines_multiple_params_same_site(self) -> None:
        data = {
            "value": {
                "timeSeries": [
                    self._make_time_series("03287500", "Elkhorn Creek", "00060", "150.0"),
                    self._make_time_series("03287500", "Elkhorn Creek", "00065", "3.2"),
                    self._make_time_series("03287500", "Elkhorn Creek", "00010", "15.5"),
                ]
            }
        }
        result = _parse_iv_response(data)
        assert len(result) == 1
        obs = result[0]
        assert obs["discharge_cfs"] == 150.0
        assert obs["gage_height_ft"] == 3.2
        assert obs["water_temp_c"] == 15.5

    def test_multiple_sites(self) -> None:
        data = {
            "value": {
                "timeSeries": [
                    self._make_time_series("03287500", "Site A", "00060", "100"),
                    self._make_time_series("03288000", "Site B", "00060", "200"),
                ]
            }
        }
        result = _parse_iv_response(data)
        assert len(result) == 2

    def test_handles_nodata_sentinel(self) -> None:
        data = {
            "value": {
                "timeSeries": [
                    self._make_time_series("03287500", "Elkhorn Creek", "00060", "-999999")
                ]
            }
        }
        result = _parse_iv_response(data)
        assert result[0]["discharge_cfs"] is None

    def test_handles_empty_time_series(self) -> None:
        data = {"value": {"timeSeries": []}}
        result = _parse_iv_response(data)
        assert result == []

    def test_handles_empty_values(self) -> None:
        ts = self._make_time_series("03287500", "Test", "00060", "100")
        ts["values"] = [{"value": []}]
        data = {"value": {"timeSeries": [ts]}}
        result = _parse_iv_response(data)
        assert result == []


# ── Integration tests: router endpoints ──────────────────────────────


@pytest.fixture()
def client() -> TestClient:
    from watershediq.main import app

    return TestClient(app)


class TestStreamflowEndpoint:
    """Tests for GET /data/usgs/iv."""

    def test_requires_site_nos_or_bbox(self, client: TestClient) -> None:
        resp = client.get("/data/usgs/iv")
        assert resp.status_code == 422

    def test_rejects_empty_params(self, client: TestClient) -> None:
        resp = client.get("/data/usgs/iv", params={})
        assert resp.status_code == 422


class TestGagesEndpoint:
    """Tests for GET /data/usgs/gages."""

    def test_requires_bbox(self, client: TestClient) -> None:
        resp = client.get("/data/usgs/gages")
        assert resp.status_code == 422


class TestFlowlinesEndpoint:
    """Tests for GET /data/nldi/flowlines."""

    def test_requires_huc8_or_comid(self, client: TestClient) -> None:
        resp = client.get("/data/nldi/flowlines")
        assert resp.status_code == 422


class TestBasinEndpoint:
    """Tests for GET /data/nldi/basin."""

    def test_requires_comid(self, client: TestClient) -> None:
        resp = client.get("/data/nldi/basin")
        assert resp.status_code == 422


class TestStacEndpoint:
    """Tests for GET /data/stac/dem."""

    def test_requires_bbox(self, client: TestClient) -> None:
        resp = client.get("/data/stac/dem")
        assert resp.status_code == 422


class TestStoretEndpoint:
    """Tests for GET /data/storet/results."""

    def test_requires_at_least_one_param(self, client: TestClient) -> None:
        resp = client.get("/data/storet/results")
        assert resp.status_code == 422


# ── Unit tests: STAC resolution selection ────────────────────────────


class TestSelectBestResolution:
    """Tests for stac_client.select_best_resolution."""

    def test_selects_1m_over_10m(self) -> None:
        tiles = [
            {"tile_id": "a", "gsd": 1.0, "collection": "3dep-seamless"},
            {"tile_id": "b", "gsd": 10.0, "collection": "3dep-seamless"},
        ]
        selected, label, res = select_best_resolution(tiles)
        assert label == "1m 3DEP"
        assert res == 1.0
        assert len(selected) == 1
        assert selected[0]["tile_id"] == "a"

    def test_falls_back_to_10m(self) -> None:
        tiles = [
            {"tile_id": "c", "gsd": 10.0, "collection": "3dep-seamless"},
        ]
        selected, label, res = select_best_resolution(tiles)
        assert label == "10m 3DEP"
        assert res == 10.0

    def test_empty_tiles(self) -> None:
        selected, label, res = select_best_resolution([])
        assert selected == []
        assert label == "none"
        assert res == 0.0

    def test_tiles_without_gsd_fall_through(self) -> None:
        tiles = [
            {"tile_id": "d", "gsd": None, "collection": "3dep-seamless"},
        ]
        selected, label, res = select_best_resolution(tiles)
        # No gsd means no match at any tier — returns all as fallback
        assert len(selected) == 1
        assert label == "10m 3DEP"


# ── Unit tests: STORET WQX parsing ───────────────────────────────────


class TestParseWqxResults:
    """Tests for storet_client._parse_wqx_results."""

    def test_parses_standard_result(self) -> None:
        results = [
            {
                "MonitoringLocationIdentifier": "USGS-03287500",
                "MonitoringLocationName": "Elkhorn Creek",
                "CharacteristicName": "Dissolved oxygen (DO)",
                "ResultMeasureValue": "8.5",
                "ResultMeasure/MeasureUnitCode": "mg/l",
                "ActivityStartDate": "2026-03-15",
                "ActivityStartTime/Time": "14:30:00",
                "LatitudeMeasure": 38.123,
                "LongitudeMeasure": -84.567,
            }
        ]
        parsed = _parse_wqx_results(results)
        assert len(parsed) == 1
        obs = parsed[0]
        assert obs["monitoring_location_id"] == "USGS-03287500"
        assert obs["characteristic_name"] == "Dissolved oxygen (DO)"
        assert obs["result_value"] == 8.5
        assert obs["result_unit"] == "mg/l"
        assert obs["location"] is not None
        assert obs["location"]["geometry"]["coordinates"] == [-84.567, 38.123]

    def test_handles_missing_value(self) -> None:
        results = [
            {
                "MonitoringLocationIdentifier": "USGS-03287500",
                "MonitoringLocationName": "Test",
                "CharacteristicName": "pH",
                "ResultMeasureValue": None,
                "ResultMeasure/MeasureUnitCode": "std units",
                "ActivityStartDate": "2026-03-15",
            }
        ]
        parsed = _parse_wqx_results(results)
        assert len(parsed) == 1
        assert parsed[0]["result_value"] is None

    def test_skips_record_without_date(self) -> None:
        results = [
            {
                "MonitoringLocationIdentifier": "USGS-03287500",
                "MonitoringLocationName": "Test",
                "CharacteristicName": "pH",
                "ResultMeasureValue": "7.0",
                "ActivityStartDate": "",
            }
        ]
        parsed = _parse_wqx_results(results)
        assert len(parsed) == 0

    def test_empty_results(self) -> None:
        parsed = _parse_wqx_results([])
        assert parsed == []

    def test_handles_non_numeric_value(self) -> None:
        results = [
            {
                "MonitoringLocationIdentifier": "TEST-001",
                "MonitoringLocationName": "Test",
                "CharacteristicName": "Color",
                "ResultMeasureValue": "Present",
                "ActivityStartDate": "2026-01-01",
            }
        ]
        parsed = _parse_wqx_results(results)
        assert len(parsed) == 1
        assert parsed[0]["result_value"] is None
