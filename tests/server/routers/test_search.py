"""
Tests for the ``/api/search`` endpoint.
"""

import datetime as dt

import pytest
from fastapi.testclient import TestClient


class TestSearch:
    """Tests for GET /api/search."""

    def test_search_basic(self, test_client: TestClient) -> None:
        """A basic search query returns a list (empty table = empty list)."""
        response = test_client.get("/api/search", params={"query": "test"})
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)

    def test_search_empty_query(self, test_client: TestClient) -> None:
        """An empty query returns an empty list."""
        response = test_client.get("/api/search", params={"query": ""})
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) == 0

    def test_search_custom_limit(self, test_client: TestClient) -> None:
        """The limit parameter is accepted."""
        response = test_client.get("/api/search", params={"query": "test", "limit": 10})
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)

    def test_search_with_q_alias(self, test_client: TestClient) -> None:
        """The 'q' query parameter is accepted."""
        response = test_client.get("/api/search", params={"q": "yellowstone"})
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)

    def test_search_with_filters(self, test_client: TestClient) -> None:
        """Filter parameters (state, electric, pets, rv length) are accepted."""
        response = test_client.get(
            "/api/search",
            params={
                "q": "pines",
                "state": "CA",
                "has_electric": True,
                "pets_allowed": True,
                "min_rv_length": 30,
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)


class TestSearchExplore:
    """Tests for GET /api/search/explore."""

    def test_search_explore_empty(self, test_client: TestClient) -> None:
        """Exploration on empty table returns zero results and default structure."""
        response = test_client.get("/api/search/explore", params={"query": "test"})
        assert response.status_code == 200
        data = response.json()
        assert "items" in data
        assert "total" in data
        assert "facets" in data
        assert data["total"] == 0
        assert data["items"] == []
        assert data["page"] == 1
        assert data["page_size"] == 20
        assert data["total_pages"] == 1

    def test_search_explore_pagination_params(self, test_client: TestClient) -> None:
        """Pagination and sorting parameters are accepted."""
        response = test_client.get(
            "/api/search/explore",
            params={
                "q": "yosemite",
                "page": 2,
                "page_size": 10,
                "sort_by": "name_asc",
                "state": "CA",
                "has_electric": True,
                "pets_allowed": True,
                "min_rv_length": 25,
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["page"] == 2
        assert data["page_size"] == 10
        assert "providers" in data["facets"]
        assert "states" in data["facets"]
        assert "entity_types" in data["facets"]


class TestSearchBounds:
    """Bound live-search requests without changing successful response shapes."""

    def test_search_limit_bounds(self, test_client: TestClient) -> None:
        """Reject limits that exceed the supported autocomplete range."""
        for limit in (0, -1, 101):
            response = test_client.get(
                "/api/search", params={"q": "Pines", "limit": limit}
            )
            assert response.status_code == 422

    def test_search_query_bounds(self, test_client: TestClient) -> None:
        """Bound token work for both endpoints and query aliases."""
        for path in ("/api/search", "/api/search/explore", "/api/search/map/summary"):
            for alias in ("q", "query"):
                response = test_client.get(path, params={alias: "x" * 201})
                assert response.status_code == 422


class TestSearchMap:
    """Public map endpoints preserve catalog discovery and validate bounds."""

    def test_empty_summary(self, test_client: TestClient) -> None:
        """No catalog locations is an explicit successful empty summary."""
        response = test_client.get("/api/search/map/summary")
        assert response.status_code == 200
        assert response.json()["bounds"] is None
        assert response.json()["mappable_total"] == 0

    def test_invalid_viewports(self, test_client: TestClient) -> None:
        """Missing, reversed, equal and nonfinite map bounds are rejected."""
        invalid_params: list[dict[str, str | int]] = [
            {},
            {"west": 0, "east": 0, "south": -1, "north": 1, "zoom": 1},
            {"west": -1, "east": 1, "south": 2, "north": 1, "zoom": 1},
            {"west": 180, "east": -180, "south": -1, "north": 1, "zoom": 1},
            {"west": "nan", "east": 1, "south": 0, "north": 1, "zoom": 1},
        ]
        for params in invalid_params:
            assert test_client.get("/api/search/map", params=params).status_code == 422

    def test_valid_world_and_invalid_cells(self, test_client: TestClient) -> None:
        """World view is valid but malformed member identifiers are not."""
        params = {"west": -180, "east": 180, "south": -90, "north": 90, "zoom": 19}
        result = test_client.get("/api/search/map", params=params)
        assert result.status_code == 200
        assert len(result.json()["features"]) <= 512
        for cell in ["bad", "21:0:0", "1:2:0", "1:0:1"]:
            assert (
                test_client.get(
                    "/api/search/map/members", params={**params, "cell_id": cell}
                ).status_code
                == 422
            )


class TestExploreViewport:
    """Validate optional list extents with the same rules as map requests."""

    def test_optional_bounds(self, test_client: TestClient) -> None:
        """Accept complete dateline bounds, rejecting partial or invalid extents."""
        valid = {"west": 179, "south": -1, "east": -179, "north": 1}
        assert test_client.get("/api/search/explore", params=valid).status_code == 200
        invalid: tuple[dict[str, int | str], ...] = (
            {"west": 0},
            {**valid, "north": -2},
            {**valid, "west": 181},
            {**valid, "south": "nan"},
            {**valid, "east": 179},
        )
        for bounds in invalid:
            assert (
                test_client.get("/api/search/explore", params=bounds).status_code == 422
            )


class TestExploreAdaFilter:
    """Expose ada_accessible across explore list and map endpoints."""

    def test_explore_and_map_filter_ada_accessible(
        self, test_client: TestClient
    ) -> None:
        """ada_accessible=true restricts both list and map summaries to ADA destinations."""
        from camply.db.models import Search
        from tests.server.conftest import seed_data

        seed_data(
            [
                Search(
                    id="Campground/1/area030/ada",
                    entity_type="Campground",
                    provider_id=1,
                    provider_name="Recreation.gov",
                    campground_id="ada-030",
                    campground_name="Accessible Pines",
                    state="CA",
                    latitude=37.7,
                    longitude=-119.5,
                    reservable=True,
                    ada_accessible=True,
                ),
                Search(
                    id="Campground/1/area030/std",
                    entity_type="Campground",
                    provider_id=1,
                    provider_name="Recreation.gov",
                    campground_id="std-030",
                    campground_name="Standard Pines",
                    state="CA",
                    latitude=37.8,
                    longitude=-119.6,
                    reservable=True,
                    ada_accessible=False,
                ),
            ]
        )

        explore = test_client.get(
            "/api/search/explore", params={"q": "Pines", "ada_accessible": "true"}
        )
        assert explore.status_code == 200
        payload = explore.json()
        assert payload["total"] == 1
        assert [item["campground_id"] for item in payload["items"]] == ["ada-030"]

        summary = test_client.get(
            "/api/search/map/summary", params={"q": "Pines", "ada_accessible": "true"}
        )
        assert summary.status_code == 200
        assert summary.json()["total"] == 1


def test_reservable_search_filters_before_pagination_and_mapping(
    test_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only bookable, in-season results contribute to the list and map."""
    from camply.db.models import Campground, Provider, RecreationArea, Search
    from camply.server.routers import search
    from tests.server.conftest import seed_data

    class SummerDate(dt.date):
        """Use a fixed month inside the published catalog year."""

        @classmethod
        def today(cls) -> dt.date:
            """Return a date before the seasonal campground opens."""
            return cls(2026, 7, 1)

    monkeypatch.setattr(search, "date", SummerDate)
    seed_data([Provider(id=13, name="ReserveAmerica", url="https://example.com")])
    seed_data(
        [
            RecreationArea(id="seasonal-park", provider_id=13, name="Seasonal Park"),
            Campground(
                id="bookable",
                provider_id=13,
                name="Test Pines Bookable Camp",
                details={
                    "hours": [
                        {"label": "Season: Peak", "value": "2026-00-01 - 2026-01-01"}
                    ]
                },
            ),
            Campground(
                id="off-season",
                provider_id=13,
                recreation_area_id="seasonal-park",
                name="Test Pines Seasonal Camp",
                details={
                    "hours": [
                        {"label": "Season: Peak", "value": "2026-08-01 - 2026-09-15"}
                    ]
                },
            ),
            *[
                Search(
                    id=f"reservable-test-{key}",
                    entity_type=entity,
                    provider_id=provider_id,
                    provider_name=provider_name,
                    recreation_area_id=key if entity == "RecreationArea" else None,
                    campground_id=key if entity == "Campground" else None,
                    campground_name=f"Test Pines {key}"
                    if entity == "Campground"
                    else None,
                    recreation_area_name=f"Test Pines {key}"
                    if entity == "RecreationArea"
                    else None,
                    reservable=reservable,
                    latitude=39,
                    longitude=-119,
                    state="CA",
                )
                for key, entity, provider_id, provider_name, reservable in [
                    ("bookable", "Campground", 13, "ReserveAmerica", True),
                    ("walk-up", "Campground", 1, "Recreation.gov", False),
                    ("empty-park", "RecreationArea", 1, "Recreation.gov", False),
                    ("off-season", "Campground", 13, "ReserveAmerica", True),
                    ("seasonal-park", "RecreationArea", 13, "ReserveAmerica", True),
                ]
            ],
        ]
    )
    params = {"q": "Test Pines"}
    suggestions = test_client.get("/api/search", params=params).json()
    assert {
        item["campground_id"] or item["recreation_area_id"] for item in suggestions
    } == {
        "bookable",
        "off-season",
        "seasonal-park",
    }
    for opt_out, total in (({}, 1), ({"reservable": "false"}, 5)):
        filters = {**params, **opt_out}
        listing = test_client.get(
            "/api/search/explore", params={**filters, "page_size": 1}
        ).json()
        assert listing["total"] == listing["total_pages"] == total
        assert listing["facets"]["states"] == {"CA": total}
        summary = test_client.get("/api/search/map/summary", params=filters).json()
        assert summary["mappable_total"] == total
        bounds = {"west": -120, "east": -118, "south": 38, "north": 40}
        features = test_client.get(
            "/api/search/map", params={**filters, **bounds, "zoom": 12}
        ).json()
        assert features["represented_total"] == total
        members = test_client.get(
            "/api/search/map/members",
            params={**filters, **bounds, "cell_id": features["features"][0]["cell_id"]},
        ).json()
        assert members["total"] == total
        if total == 1:
            assert listing["items"][0]["campground_id"] == "bookable"
            assert members["items"][0]["campground_id"] == "bookable"


class TestSearchHardening:
    """Verify offset caps, token caps, and public Cache-Control headers."""

    def test_explore_offset_cap_and_clamped_total_pages(
        self, test_client: TestClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Offsets at 50,000 pass; offsets above 50,000 fail with 422 before querying."""
        from unittest.mock import AsyncMock

        from camply.db.models import Search

        search_mock = AsyncMock(return_value=([], 120_000, {}))
        monkeypatch.setattr(Search, "search", search_mock)

        allowed = test_client.get(
            "/api/search/explore", params={"page": 501, "page_size": 100}
        )
        assert allowed.status_code == 200
        assert allowed.json()["total"] == 120_000
        assert allowed.json()["total_pages"] == 501
        assert "public" in allowed.headers["cache-control"]
        assert search_mock.await_count == 1

        blocked = test_client.get(
            "/api/search/explore", params={"page": 502, "page_size": 100}
        )
        assert blocked.status_code == 422
        assert search_mock.await_count == 1

    def test_search_token_cap_bounds_text_predicates(self) -> None:
        """Both SQLite and PostgreSQL text searches cap tokens at MAX_SEARCH_TOKENS."""
        from camply.db.models.search import (
            MAX_SEARCH_TOKENS,
            Search,
            _build_postgres_text_search,
            _build_sqlite_text_search,
        )

        term = " ".join(f"word{i}" for i in range(25))
        sqlite_filter, _ = _build_sqlite_text_search(Search, term)
        assert len(sqlite_filter.clauses) == MAX_SEARCH_TOKENS

        pg_filter, _ = _build_postgres_text_search(Search, term)
        assert len(pg_filter.clauses) == MAX_SEARCH_TOKENS

    def test_public_catalog_endpoints_emit_public_cache_control(
        self, test_client: TestClient
    ) -> None:
        """Public catalog reads advertise edge caching."""
        for path in (
            "/api/providers",
            "/api/offerings?kind=wilderness_permit",
            "/api/search?q=pines",
            "/api/campground/1/cg_1",
            "/api/rec-area/1/rec_area_1/monitoring-campgrounds",
        ):
            resp = test_client.get(path)
            assert resp.status_code == 200
            assert resp.headers["cache-control"].startswith("public,")

        too_long = test_client.get(
            "/api/rec-area/1/rec_area_1/monitoring-campgrounds",
            params={"query": "a" * 201},
        )
        assert too_long.status_code == 422

    def test_offerings_offset_bounds(self, test_client: TestClient) -> None:
        """Reject /api/offerings offsets above 50,000 with HTTP 422."""
        allowed = test_client.get(
            "/api/offerings",
            params={"kind": "wilderness_permit", "offset": 50_000},
        )
        assert allowed.status_code == 200

        blocked = test_client.get(
            "/api/offerings",
            params={"kind": "wilderness_permit", "offset": 50_001},
        )
        assert blocked.status_code == 422
