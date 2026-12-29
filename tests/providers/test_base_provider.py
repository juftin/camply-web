"""
Tests for the BaseProvider abstract class, retry transport, and circuit breaker.
"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import httpx2
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from camply.db.models import Campground, Provider, RecreationArea, Search
from camply.db.models.base import Base
from camply.providers.base import (
    BaseProvider,
    DatabasePopulator,
    ProviderCircuitBreaker,
    RetryStrategy,
    RetryTransport,
)
from camply.providers.errors import CircuitBreakerOpenError, ProviderRateLimitedError

# ===========================================================================
# Concrete subclass for testing BaseProvider
# ===========================================================================


class ConcreteProvider(BaseProvider):
    """Minimal concrete subclass of BaseProvider for testing."""

    async def search_upstream(self, query):
        return []

    async def find_availabilities(self, park_id, start_date, end_date):
        return []

    async def sync_metadata(self):
        pass

    async def populate_database(self):
        pass

    @property
    def provider(self):
        from camply.db.models import Provider

        return Provider(id=1, name="TestProvider", url="https://test.provider")

    @classmethod
    def get_rec_area_url(cls, rec_area_id):
        return f"https://test.provider/area/{rec_area_id}"

    @classmethod
    def get_campground_url(cls, campground_id, *, rec_area_id=None):
        return f"https://test.provider/camp/{campground_id}"


def test_base_campsite_url_falls_back_to_campground() -> None:
    """Providers without a direct site URL keep the campground page."""
    assert (
        ConcreteProvider.get_campsite_url(
            campground_id="123", campsite_id="456", rec_area_id="789"
        )
        == "https://test.provider/camp/123"
    )


@pytest.fixture
def anyio_backend() -> str:
    """Limit anyio to asyncio backend only (trio is not installed)."""
    return "asyncio"


# ===========================================================================
# RetryStrategy tests
# ===========================================================================


class TestRetryStrategy:
    """Tests for the RetryStrategy dataclass."""

    def test_defaults(self) -> None:
        strategy = RetryStrategy()
        assert strategy.max_retries == 3
        assert strategy.base_delay == 1.0
        assert strategy.max_delay == 60.0
        assert strategy.backoff_factor == 2.0
        assert strategy.jitter is True
        assert strategy.retry_on_429 is True
        assert strategy.retry_on_5xx is True
        assert strategy.retry_on_connection_errors is True

    def test_custom_values(self) -> None:
        strategy = RetryStrategy(
            max_retries=5,
            base_delay=2.0,
            max_delay=120.0,
            backoff_factor=3.0,
            jitter=False,
            retry_on_429=False,
        )
        assert strategy.max_retries == 5
        assert strategy.base_delay == 2.0
        assert strategy.max_delay == 120.0
        assert strategy.backoff_factor == 3.0
        assert strategy.jitter is False
        assert strategy.retry_on_429 is False


class TestRetryStrategyProviderOverride:
    """Tests for overriding retry strategy on BaseProvider subclasses."""

    def test_provider_default_retry_strategy(self) -> None:
        class CustomProvider(ConcreteProvider):
            pass

        provider = CustomProvider()
        strategy = provider.retry_strategy
        assert isinstance(strategy, RetryStrategy)
        assert strategy.max_retries == 3

    def test_provider_overrides_retry_strategy(self) -> None:
        class CustomProvider(ConcreteProvider):
            @property
            def retry_strategy(self) -> RetryStrategy:
                return RetryStrategy(
                    max_retries=7,
                    base_delay=3.0,
                    max_delay=90.0,
                )

        provider = CustomProvider()
        strategy = provider.retry_strategy
        assert strategy.max_retries == 7
        assert strategy.base_delay == 3.0
        assert strategy.max_delay == 90.0


# ===========================================================================
# Helper for building responses
# ===========================================================================


def _make_response(
    status_code: int, headers: dict[str, str] | None = None
) -> httpx2.Response:
    """Helper to build a minimal ``httpx2.Response`` for testing."""
    return httpx2.Response(
        status_code=status_code,
        headers=headers or {},
        request=httpx2.Request("GET", "https://example.com/api"),
    )


class _TransportMixin:
    """Mixin providing a convenience method for running requests through a transport."""

    @staticmethod
    async def _run_request(transport: RetryTransport) -> httpx2.Response:
        """Send a basic GET request through *transport*."""
        request = httpx2.Request("GET", "https://example.com/api")
        return await transport.handle_async_request(request)


# ===========================================================================
# RetryTransport tests
# ===========================================================================


class TestRetryTransportUnit(_TransportMixin):
    """Unit tests for ``RetryTransport`` using mocked inner transports."""

    pytestmark = pytest.mark.anyio

    # ── normal request ─────────────────────────────────────────────────

    async def test_normal_request_succeeds_on_first_try(self) -> None:
        strategy = RetryStrategy(max_retries=3, jitter=False)
        transport = RetryTransport(retry_strategy=strategy)
        transport._inner = MagicMock(spec=httpx2.AsyncHTTPTransport)

        response_200 = _make_response(200)
        transport._inner.handle_async_request = AsyncMock(return_value=response_200)

        response = await self._run_request(transport)
        assert response.status_code == 200
        transport._inner.handle_async_request.assert_awaited_once()

    # ── 429 handling ───────────────────────────────────────────────────

    async def test_retries_on_429_with_exponential_backoff(self) -> None:
        strategy = RetryStrategy(max_retries=3, jitter=False)
        transport = RetryTransport(retry_strategy=strategy)
        transport._inner = MagicMock(spec=httpx2.AsyncHTTPTransport)

        response_429 = _make_response(429)
        response_200 = _make_response(200)

        transport._inner.handle_async_request = AsyncMock(
            side_effect=[response_429, response_429, response_429, response_200]
        )

        response = await self._run_request(transport)
        assert response.status_code == 200
        assert (
            transport._inner.handle_async_request.await_count == 4
        )  # 3 retries + 1 initial

    async def test_retries_on_429_uses_retry_after_header(self) -> None:
        strategy = RetryStrategy(max_retries=2, jitter=False)
        transport = RetryTransport(retry_strategy=strategy)
        transport._inner = MagicMock(spec=httpx2.AsyncHTTPTransport)

        response_429 = _make_response(429, headers={"Retry-After": "0.01"})
        response_200 = _make_response(200)

        transport._inner.handle_async_request = AsyncMock(
            side_effect=[response_429, response_200]
        )

        response = await self._run_request(transport)
        assert response.status_code == 200

    async def test_exhausts_retries_and_raises_on_429(self) -> None:
        strategy = RetryStrategy(max_retries=2, jitter=False)
        transport = RetryTransport(retry_strategy=strategy)
        transport._inner = MagicMock(spec=httpx2.AsyncHTTPTransport)

        response_429 = _make_response(429)
        transport._inner.handle_async_request = AsyncMock(
            side_effect=[response_429, response_429, response_429]
        )

        with pytest.raises(ProviderRateLimitedError) as excinfo:
            await self._run_request(transport)
        assert "Rate limited" in str(excinfo.value)

    async def test_does_not_retry_on_429_when_disabled(self) -> None:
        strategy = RetryStrategy(max_retries=3, jitter=False, retry_on_429=False)
        transport = RetryTransport(retry_strategy=strategy)
        transport._inner = MagicMock(spec=httpx2.AsyncHTTPTransport)

        response_429 = _make_response(429)
        transport._inner.handle_async_request = AsyncMock(return_value=response_429)

        response = await self._run_request(transport)
        assert response.status_code == 429
        transport._inner.handle_async_request.assert_awaited_once()

    # ── 5xx handling ───────────────────────────────────────────────────

    async def test_retries_on_5xx(self) -> None:
        strategy = RetryStrategy(max_retries=2, jitter=False)
        transport = RetryTransport(retry_strategy=strategy)
        transport._inner = MagicMock(spec=httpx2.AsyncHTTPTransport)

        response_500 = _make_response(500)
        response_200 = _make_response(200)

        transport._inner.handle_async_request = AsyncMock(
            side_effect=[response_500, response_500, response_200]
        )

        response = await self._run_request(transport)
        assert response.status_code == 200
        assert transport._inner.handle_async_request.await_count == 3

    async def test_exhausts_retries_and_returns_last_5xx_response(self) -> None:
        """When all retries are exhausted on 5xx, returns the last response."""
        strategy = RetryStrategy(max_retries=2, jitter=False)
        transport = RetryTransport(retry_strategy=strategy)
        transport._inner = MagicMock(spec=httpx2.AsyncHTTPTransport)

        response_500 = _make_response(500)
        transport._inner.handle_async_request = AsyncMock(
            side_effect=[response_500, response_500, response_500]
        )

        # Transport returns the last 5xx response instead of raising
        response = await self._run_request(transport)
        assert response.status_code == 500

    async def test_does_not_retry_on_5xx_when_disabled(self) -> None:
        strategy = RetryStrategy(max_retries=3, jitter=False, retry_on_5xx=False)
        transport = RetryTransport(retry_strategy=strategy)
        transport._inner = MagicMock(spec=httpx2.AsyncHTTPTransport)

        response_500 = _make_response(500)
        transport._inner.handle_async_request = AsyncMock(return_value=response_500)

        response = await self._run_request(transport)
        assert response.status_code == 500
        transport._inner.handle_async_request.assert_awaited_once()

    # ── 4xx non-429 handling ───────────────────────────────────────────

    async def test_does_not_retry_on_4xx_non_429(self) -> None:
        strategy = RetryStrategy(max_retries=3, jitter=False)
        transport = RetryTransport(retry_strategy=strategy)
        transport._inner = MagicMock(spec=httpx2.AsyncHTTPTransport)

        response_404 = _make_response(404)
        transport._inner.handle_async_request = AsyncMock(return_value=response_404)

        response = await self._run_request(transport)
        assert response.status_code == 404
        transport._inner.handle_async_request.assert_awaited_once()

    async def test_does_not_retry_on_400(self) -> None:
        strategy = RetryStrategy(max_retries=3, jitter=False)
        transport = RetryTransport(retry_strategy=strategy)
        transport._inner = MagicMock(spec=httpx2.AsyncHTTPTransport)

        response_400 = _make_response(400)
        transport._inner.handle_async_request = AsyncMock(return_value=response_400)

        response = await self._run_request(transport)
        assert response.status_code == 400
        transport._inner.handle_async_request.assert_awaited_once()

    async def test_does_not_retry_on_401(self) -> None:
        strategy = RetryStrategy(max_retries=3, jitter=False)
        transport = RetryTransport(retry_strategy=strategy)
        transport._inner = MagicMock(spec=httpx2.AsyncHTTPTransport)

        response_401 = _make_response(401)
        transport._inner.handle_async_request = AsyncMock(return_value=response_401)

        response = await self._run_request(transport)
        assert response.status_code == 401
        transport._inner.handle_async_request.assert_awaited_once()

    async def test_does_not_retry_on_403(self) -> None:
        strategy = RetryStrategy(max_retries=3, jitter=False)
        transport = RetryTransport(retry_strategy=strategy)
        transport._inner = MagicMock(spec=httpx2.AsyncHTTPTransport)

        response_403 = _make_response(403)
        transport._inner.handle_async_request = AsyncMock(return_value=response_403)

        response = await self._run_request(transport)
        assert response.status_code == 403
        transport._inner.handle_async_request.assert_awaited_once()

    # ── Connection errors ──────────────────────────────────────────────

    async def test_retries_on_connect_error(self) -> None:
        strategy = RetryStrategy(max_retries=2, jitter=False)
        transport = RetryTransport(retry_strategy=strategy)
        transport._inner = MagicMock(spec=httpx2.AsyncHTTPTransport)

        response_200 = _make_response(200)
        transport._inner.handle_async_request = AsyncMock(
            side_effect=[
                httpx2.ConnectError("Connection refused"),
                response_200,
            ]
        )

        response = await self._run_request(transport)
        assert response.status_code == 200
        assert transport._inner.handle_async_request.await_count == 2

    async def test_retries_on_timeout_error(self) -> None:
        strategy = RetryStrategy(max_retries=2, jitter=False)
        transport = RetryTransport(retry_strategy=strategy)
        transport._inner = MagicMock(spec=httpx2.AsyncHTTPTransport)

        response_200 = _make_response(200)
        transport._inner.handle_async_request = AsyncMock(
            side_effect=[
                httpx2.TimeoutException("Timed out"),
                response_200,
            ]
        )

        response = await self._run_request(transport)
        assert response.status_code == 200

    async def test_exhausts_retries_on_connection_error(self) -> None:
        strategy = RetryStrategy(max_retries=2, jitter=False)
        transport = RetryTransport(retry_strategy=strategy)
        transport._inner = MagicMock(spec=httpx2.AsyncHTTPTransport)

        transport._inner.handle_async_request = AsyncMock(
            side_effect=httpx2.ConnectError("Connection refused")
        )

        with pytest.raises(httpx2.ConnectError):
            await self._run_request(transport)

        assert (
            transport._inner.handle_async_request.await_count == 3
        )  # 1 initial + 2 retries

    # ── Retry-After header parsing ─────────────────────────────────────

    async def test_retry_after_parses_int(self) -> None:
        delay = RetryTransport._parse_retry_after(
            _make_response(429, headers={"Retry-After": "5"})
        )
        assert delay == 5.0

    async def test_retry_after_parses_float(self) -> None:
        delay = RetryTransport._parse_retry_after(
            _make_response(429, headers={"Retry-After": "2.5"})
        )
        assert delay == 2.5

    async def test_retry_after_none_when_missing(self) -> None:
        delay = RetryTransport._parse_retry_after(_make_response(429))
        assert delay is None

    async def test_retry_after_none_when_invalid(self) -> None:
        delay = RetryTransport._parse_retry_after(
            _make_response(429, headers={"Retry-After": "not-a-number"})
        )
        assert delay is None


# ===========================================================================
# Circuit Breaker tests
# ===========================================================================


class TestProviderCircuitBreaker:
    """Tests for ProviderCircuitBreaker."""

    def setup_method(self) -> None:
        """Clean circuit breaker state between tests."""
        ProviderCircuitBreaker._state.clear()
        ProviderCircuitBreaker._locks.clear()

    def test_initial_state_is_closed(self) -> None:
        cb = ProviderCircuitBreaker("TestProvider")
        assert cb.state == ProviderCircuitBreaker.CLOSED
        assert cb.consecutive_failures == 0

    @pytest.mark.anyio
    async def test_opens_after_failure_threshold(self) -> None:
        cb = ProviderCircuitBreaker(
            "TestProvider", failure_threshold=3, recovery_timeout=9999
        )
        for _ in range(3):
            await cb.on_failure()

        assert cb.state == ProviderCircuitBreaker.OPEN
        assert cb.consecutive_failures == 3

    @pytest.mark.anyio
    async def test_raises_circuit_breaker_open_error(self) -> None:
        cb = ProviderCircuitBreaker(
            "TestProvider", failure_threshold=2, recovery_timeout=9999
        )
        await cb.on_failure()
        await cb.on_failure()
        assert cb.state == ProviderCircuitBreaker.OPEN

        with pytest.raises(CircuitBreakerOpenError) as excinfo:
            await cb.check()
        assert "Circuit breaker is OPEN" in str(excinfo.value)

    @pytest.mark.anyio
    async def test_closes_after_success(self) -> None:
        cb = ProviderCircuitBreaker(
            "TestProvider", failure_threshold=2, recovery_timeout=9999
        )
        await cb.on_failure()
        await cb.on_failure()
        assert cb.state == ProviderCircuitBreaker.OPEN

        cb.reset()
        assert cb.state == ProviderCircuitBreaker.CLOSED
        assert cb.consecutive_failures == 0

    @pytest.mark.anyio
    async def test_half_open_after_recovery_timeout(self) -> None:
        cb = ProviderCircuitBreaker(
            "TestProvider", failure_threshold=2, recovery_timeout=0.01
        )
        await cb.on_failure()
        await cb.on_failure()
        assert cb.state == cb.OPEN

        # Wait for recovery timeout
        await asyncio.sleep(0.02)

        # check() should transition to half-open
        await cb.check()
        assert cb.state == cb.HALF_OPEN

    @pytest.mark.anyio
    async def test_half_open_allows_one_request_and_closes_on_success(self) -> None:
        cb = ProviderCircuitBreaker(
            "TestProvider", failure_threshold=2, recovery_timeout=0.01
        )
        await cb.on_failure()
        await cb.on_failure()
        await asyncio.sleep(0.02)

        await cb.check()
        assert cb.state == cb.HALF_OPEN

        await cb.on_success()
        assert cb.state == cb.CLOSED
        assert cb.consecutive_failures == 0

    @pytest.mark.anyio
    async def test_half_open_reopens_on_failure(self) -> None:
        cb = ProviderCircuitBreaker(
            "TestProvider", failure_threshold=2, recovery_timeout=0.01
        )
        await cb.on_failure()
        await cb.on_failure()
        await asyncio.sleep(0.02)

        await cb.check()  # transitions to HALF_OPEN
        await cb.on_failure()

        # New failure increments counter: 2 + 1 = 3 (still >= 2) → OPEN
        assert cb.state == cb.OPEN
        assert cb.consecutive_failures == 3

    @pytest.mark.anyio
    async def test_reset_clears_state(self) -> None:
        cb = ProviderCircuitBreaker("TestProvider", failure_threshold=3)
        await cb.on_failure()
        await cb.on_failure()
        cb.reset()
        assert cb.state == cb.CLOSED
        assert cb.consecutive_failures == 0

    def test_concurrent_providers_have_separate_state(self) -> None:
        cb_a = ProviderCircuitBreaker("ProviderA", failure_threshold=2)
        cb_b = ProviderCircuitBreaker("ProviderB", failure_threshold=3)

        asyncio.run(cb_a.on_failure())
        asyncio.run(cb_a.on_failure())

        assert cb_a.state == cb_a.OPEN
        assert cb_b.state == cb_b.CLOSED


# ===========================================================================
# Circuit Breaker integration with RetryTransport
# ===========================================================================


class TestRetryTransportWithCircuitBreaker(_TransportMixin):
    """Tests that the transport properly integrates with the circuit breaker."""

    pytestmark = pytest.mark.anyio

    def setup_method(self) -> None:
        ProviderCircuitBreaker._state.clear()
        ProviderCircuitBreaker._locks.clear()

    async def test_circuit_breaker_blocks_requests_when_open(self) -> None:
        cb = ProviderCircuitBreaker(
            "TestProvider", failure_threshold=2, recovery_timeout=9999
        )
        strategy = RetryStrategy(max_retries=1, jitter=False)
        transport = RetryTransport(retry_strategy=strategy, circuit_breaker=cb)

        # Set circuit to open
        await cb.on_failure()
        await cb.on_failure()
        assert cb.state == cb.OPEN

        request = httpx2.Request("GET", "https://example.com/api")
        with pytest.raises(CircuitBreakerOpenError):
            await transport.handle_async_request(request)

    async def test_circuit_breaker_records_failures_on_429(self) -> None:
        cb = ProviderCircuitBreaker(
            "TestProvider", failure_threshold=3, recovery_timeout=9999
        )
        strategy = RetryStrategy(max_retries=1, jitter=False)
        transport = RetryTransport(retry_strategy=strategy, circuit_breaker=cb)

        transport._inner = MagicMock(spec=httpx2.AsyncHTTPTransport)
        response_429 = _make_response(429)
        transport._inner.handle_async_request = AsyncMock(
            side_effect=[response_429, response_429]
        )

        with pytest.raises(ProviderRateLimitedError):
            await self._run_request(transport)

        # Yield to let fire-and-forget circuit breaker tasks complete
        await asyncio.sleep(0)

        # Circuit breaker records 1 failure — the final exhaustion after all retries
        assert cb.consecutive_failures == 1

    async def test_circuit_breaker_records_success(self) -> None:
        cb = ProviderCircuitBreaker(
            "TestProvider", failure_threshold=3, recovery_timeout=9999
        )
        strategy = RetryStrategy(max_retries=1, jitter=False)
        transport = RetryTransport(retry_strategy=strategy, circuit_breaker=cb)

        transport._inner = MagicMock(spec=httpx2.AsyncHTTPTransport)
        response_200 = _make_response(200)
        transport._inner.handle_async_request = AsyncMock(return_value=response_200)

        await self._run_request(transport)

        # Give the fire-and-forget coroutine a moment to run
        await asyncio.sleep(0.01)
        assert cb.state == cb.CLOSED


# ===========================================================================
# BaseProvider circuit breaker integration tests
# ===========================================================================


class TestBaseProviderCircuitBreakerIntegration:
    """Tests that BaseProvider properly exposes circuit breaker state."""

    def setup_method(self) -> None:
        # Clean between tests — reset state without removing class-level entries
        ConcreteProvider.reset_circuit_breaker()

    def test_circuit_breaker_state_returns_none_before_init(self) -> None:
        cb = ConcreteProvider.circuit_breaker_state()
        # May be None before any instance is created
        assert cb is None or cb["state"] == "CLOSED"

    def test_circuit_breaker_state_after_init(self) -> None:
        ConcreteProvider()
        state = ConcreteProvider.circuit_breaker_state()
        assert state is not None
        assert state["state"] == "CLOSED"

    def test_reset_circuit_breaker(self) -> None:
        provider = ConcreteProvider()
        cb = ConcreteProvider._circuit_breakers[type(provider).__name__]
        asyncio.run(cb.on_failure())
        asyncio.run(cb.on_failure())
        asyncio.run(cb.on_failure())
        asyncio.run(cb.on_failure())
        asyncio.run(cb.on_failure())
        assert cb.state == cb.OPEN

        ConcreteProvider.reset_circuit_breaker()
        assert cb.state == cb.CLOSED


# ===========================================================================
# BaseProvider tests
# ===========================================================================


class TestBaseProviderInit:
    """Tests for BaseProvider.__init__."""

    def test_init_sets_user_agent(self) -> None:
        provider = ConcreteProvider()
        assert provider.user_agent is not None
        assert isinstance(provider.user_agent, str)

    def test_init_sets_async_client(self) -> None:
        provider = ConcreteProvider()
        assert provider.async_client is not None

    def test_async_client_has_retry_transport(self) -> None:
        """The async_client should be using our RetryTransport."""
        provider = ConcreteProvider()
        assert hasattr(provider.async_client, "_transport")
        transport = provider.async_client._transport
        assert isinstance(transport, RetryTransport)

    def test_headers_property(self) -> None:
        provider = ConcreteProvider()
        headers = provider.headers
        assert "User-Agent" in headers
        assert headers["User-Agent"] == provider.user_agent

    def test_user_agent_fallback(self) -> None:
        """When fake_useragent fails, use the fallback UA string."""
        with patch(
            "fake_useragent.UserAgent",
            side_effect=Exception("No fake useragent"),
        ):
            provider = ConcreteProvider()
        assert "Mozilla" in provider.user_agent


class TestBaseProviderSearchStatements:
    """Tests for the search table SQL statements.

    These tests the SQL generation logic without executing against a real DB.
    """

    def test_search_rec_area_statement_is_insert(self) -> None:
        provider = ConcreteProvider()
        stmt = provider.search_rec_area_statement
        from sqlalchemy import Insert

        assert isinstance(stmt, Insert)

    def test_search_campground_statement_is_insert(self) -> None:
        provider = ConcreteProvider()
        stmt = provider.search_campground_statement
        from sqlalchemy import Insert

        assert isinstance(stmt, Insert)


class TestBaseProviderPopulateSearchTable:
    """Tests for populate_search_table.

    Requires an async session mock.
    """

    @pytest.mark.anyio
    async def test_populate_search_table(self) -> None:
        provider = ConcreteProvider()
        mock_session = MagicMock()
        # session.begin() returns an async context manager
        mock_ctx = MagicMock()
        mock_ctx.__aenter__ = AsyncMock(return_value=None)
        mock_ctx.__aexit__ = AsyncMock(return_value=None)
        mock_session.begin.return_value = mock_ctx
        mock_session.execute = AsyncMock()
        mock_session.commit = AsyncMock()

        await provider.populate_search_table(mock_session)

        # Should call execute at least twice (delete + rec area + campground)
        assert mock_session.execute.call_count >= 3


@pytest.mark.anyio
async def test_client_close_releases_retry_connection_pool() -> None:
    """Worker client cleanup must close the inner transport that opens sockets."""
    provider = ConcreteProvider()
    transport = provider.async_client._transport
    assert isinstance(transport, RetryTransport)
    with patch.object(
        transport._inner, "aclose", wraps=transport._inner.aclose
    ) as close_pool:
        await provider.async_client.aclose()
        close_pool.assert_awaited_once()


# ===========================================================================
# DatabasePopulator
# ===========================================================================


class TestDatabasePopulator:
    """Tests for DatabasePopulator ABC."""

    def test_abstract(self) -> None:
        """Cannot instantiate DatabasePopulator directly."""
        with pytest.raises(TypeError):
            DatabasePopulator()  # type: ignore[abstract]

    def test_concrete_subclass(self) -> None:
        class Populator(DatabasePopulator):
            async def to_database(self, session):
                pass

        p = Populator()
        assert isinstance(p, DatabasePopulator)


@pytest.mark.anyio
async def test_search_keeps_nonreservable_parks_with_bookable_campgrounds() -> None:
    """Park discovery does not require the parent park itself to be reservable."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    maker = async_sessionmaker(engine, expire_on_commit=False)
    provider = ConcreteProvider()
    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        async with maker() as session:
            session.add(
                Provider(id=1, name="TestProvider", url="https://test.provider")
            )
            await session.flush()
            session.add_all(
                [
                    RecreationArea(
                        id="park", provider_id=1, name="Park", reservable=False
                    ),
                    RecreationArea(
                        id="empty", provider_id=1, name="Empty Park", reservable=True
                    ),
                ]
            )
            await session.flush()
            session.add_all(
                [
                    Campground(
                        id="camp", provider_id=1, recreation_area_id="park", name="Camp"
                    ),
                    Campground(
                        id="walk-up",
                        provider_id=1,
                        recreation_area_id="empty",
                        name="Walk-up Camp",
                        reservable=False,
                    ),
                    Campground(
                        id="disabled",
                        provider_id=1,
                        recreation_area_id="empty",
                        name="Disabled Camp",
                        enabled=False,
                    ),
                ]
            )
            await session.flush()
            await provider.populate_search_table(session)
            rows = (await session.scalars(select(Search))).all()
            assert {row.id: row.reservable for row in rows} == {
                "RecreationArea/1/park/": True,
                "RecreationArea/1/empty/": False,
                "Campground/1/park/camp": True,
                "Campground/1/empty/walk-up": False,
            }
    finally:
        await provider.async_client.aclose()
        await engine.dispose()


@pytest.mark.anyio
async def test_client_close_reaps_circuit_breaker_updates() -> None:
    """Closing an owned provider leaves no background breaker task running."""
    provider = ConcreteProvider()
    transport = provider.async_client._transport
    assert isinstance(transport, RetryTransport)
    assert transport._circuit_breaker is not None
    release = asyncio.Event()
    with patch.object(
        transport._circuit_breaker, "on_success", side_effect=release.wait
    ):
        transport._record_success()
        tasks = tuple(transport._cb_tasks)
        close = asyncio.create_task(provider.async_client.aclose())
        await asyncio.sleep(0)
        assert not close.done()
        release.set()
        await close
        assert all(task.done() for task in tasks)
        assert not transport._cb_tasks


class TestEquipmentLengthNormalization:
    """Verify conservative vehicle length parsing and CampsiteDTO capability normalization."""

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            (35, 35),
            (28.9, 28),
            ("24 ft", 24),
            ("25'", 25),
            ("25' RV", 25),
            ("RV/Trailer up to 35ft", 35),
            ("8m", 26),
            ("10.2 meters", 33),
            ("-25 ft", None),
            ("-10 m", None),
            ("0", None),
            (0, None),
            (-5, None),
            (None, None),
            ("unlimited", None),
        ],
    )
    def test_parse_vehicle_length_feet(
        self, raw: int | float | str | None, expected: int | None
    ) -> None:
        """Convert feet/meters conservatively downward and treat <=0/unknown as None."""
        from camply.providers.utils import parse_vehicle_length_feet

        assert parse_vehicle_length_feet(raw) == expected

    def test_campsite_dto_equipment_defaults_and_fields(self) -> None:
        """CampsiteDTO exposes normalized equipment labels and optional max_vehicle_length."""
        from datetime import date

        from camply.providers.dto import CampsiteDTO, CampsiteType

        dto = CampsiteDTO(
            campsite_id="1",
            campsite_name="Site 1",
            campsite_type=CampsiteType.RV,
            capacity=6,
            available_dates=[date(2027, 7, 1)],
            is_electric=True,
            is_accessible=True,
            permitted_equipment=["RV", "Trailer"],
            max_vehicle_length=35,
        )
        assert dto.permitted_equipment == ["RV", "Trailer"]
        assert dto.max_vehicle_length == 35

        default_dto = CampsiteDTO(
            campsite_id="2",
            campsite_name="Site 2",
            campsite_type=CampsiteType.TENT,
            capacity=4,
            available_dates=[date(2027, 7, 1)],
            is_electric=False,
            is_accessible=False,
        )
        assert default_dto.permitted_equipment == []
        assert default_dto.max_vehicle_length is None


class TestBaseProviderSharedTransportState:
    """Regression tests for shared cooldown gates and state isolation on BaseProvider."""

    def setup_method(self) -> None:
        """Reset shared provider transport and circuit-breaker state before each test."""
        BaseProvider.reset_transport_state()
        ConcreteProvider.reset_circuit_breaker()

    def teardown_method(self) -> None:
        """Clean up shared provider transport state after each test."""
        BaseProvider.reset_transport_state()
        ConcreteProvider.reset_circuit_breaker()

    @pytest.mark.anyio
    async def test_two_instances_of_same_provider_share_cooldown_gate(self) -> None:
        """Two instances of the same BaseProvider subclass share one cooldown gate."""
        provider_one = ConcreteProvider()
        provider_two = ConcreteProvider()
        t1 = provider_one.async_client._transport
        t2 = provider_two.async_client._transport
        assert isinstance(t1, RetryTransport)
        assert isinstance(t2, RetryTransport)
        assert t1._cooldown_gate is t2._cooldown_gate

        t1._inner = MagicMock(spec=httpx2.AsyncHTTPTransport)
        t2._inner = MagicMock(spec=httpx2.AsyncHTTPTransport)
        t1._inner.handle_async_request = AsyncMock(
            side_effect=[
                _make_response(429, headers={"Retry-After": "0.1"}),
                _make_response(200),
            ]
        )
        t2._inner.handle_async_request = AsyncMock(return_value=_make_response(200))

        # Trigger cooldown via provider_one (retry_on_429=True succeeds on retry)
        resp1 = await provider_one.async_client.get("https://example.com/1")
        assert resp1.status_code == 200

        # Freeze the gate's clock so worker scheduling cannot consume the cooldown.
        with patch("camply.providers.cooldown.time") as clock:
            clock.monotonic.return_value = t1._cooldown_gate.cooldown_until + 1.0
            t1._cooldown_gate.trigger_cooldown(0.08, reason="429")
            assert t2._cooldown_gate.remaining_cooldown() == pytest.approx(0.08)

            BaseProvider.reset_transport_state()
            assert t2._cooldown_gate.remaining_cooldown() == 0.0

        await provider_one.async_client.aclose()
        await provider_two.async_client.aclose()

    @pytest.mark.anyio
    async def test_standalone_retry_transports_do_not_leak_cooldown(self) -> None:
        """Standalone RetryTransport() instances have isolated cooldown gates."""
        t1 = RetryTransport(retry_strategy=RetryStrategy(max_retries=1, jitter=False))
        t2 = RetryTransport(retry_strategy=RetryStrategy(max_retries=1, jitter=False))
        assert t1._cooldown_gate is not t2._cooldown_gate

        t1._cooldown_gate.trigger_cooldown(5.0, reason="429")
        assert t2._cooldown_gate.remaining_cooldown() == 0.0

        await t1.aclose()
        await t2.aclose()

    @pytest.mark.anyio
    async def test_exhausted_429_records_single_circuit_breaker_failure_and_403_no_retry(
        self,
    ) -> None:
        """Exhausted 429 records 1 breaker failure; HTTP 403 does not retry in direct mode."""
        provider = ConcreteProvider()
        transport = provider.async_client._transport
        assert isinstance(transport, RetryTransport)
        assert transport._circuit_breaker is not None
        transport._retry_strategy = RetryStrategy(
            max_retries=2, base_delay=0.01, jitter=False
        )
        transport._inner = MagicMock(spec=httpx2.AsyncHTTPTransport)
        transport._inner.handle_async_request = AsyncMock(
            side_effect=[_make_response(429), _make_response(429), _make_response(429)]
        )

        with pytest.raises(ProviderRateLimitedError):
            await provider.async_client.get("https://example.com/limited")
        await asyncio.sleep(0)
        assert transport._circuit_breaker.consecutive_failures == 1

        # Reset cooldown and check HTTP 403 is not retried in direct mode
        BaseProvider.reset_transport_state()
        transport._inner.handle_async_request = AsyncMock(
            return_value=_make_response(403)
        )
        resp_403 = await provider.async_client.get("https://example.com/forbidden")
        assert resp_403.status_code == 403
        transport._inner.handle_async_request.assert_awaited_once()

        await provider.async_client.aclose()
