"""Tests for server runtime helpers: Gunicorn config, OpenAPI export, Prometheus, and lifespan."""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from camply.server import _prometheus
from camply.server.app import app, lifespan
from camply.server.config import RuntimeMode
from camply.server.push_telemetry import (
    PushRelayAccessFilter,
    filter_push_error,
    sample_push_safe_trace,
)


class TestGunicornConfig:
    """Verify worker count defaults and environment overrides in gunicorn config."""

    def test_get_worker_count_respects_env_and_cpu_floor(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Explicit GUNICORN_WORKERS wins; single-CPU hosts still get at least 1 worker."""
        from camply.server import gunicorn as gunicorn_mod

        monkeypatch.delenv("GUNICORN_WORKERS", raising=False)
        monkeypatch.setattr(gunicorn_mod.multiprocessing, "cpu_count", lambda: 1)
        assert gunicorn_mod.get_worker_count() == 1

        monkeypatch.setattr(gunicorn_mod.multiprocessing, "cpu_count", lambda: 8)
        assert gunicorn_mod.get_worker_count() == 7

        monkeypatch.setenv("GUNICORN_WORKERS", "4")
        assert gunicorn_mod.get_worker_count() == 4

    def test_gunicorn_settings_reads_prefixed_env(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """GunicornConfig reads GUNICORN_* variables with strict case sensitivity."""
        from camply.server.gunicorn import GunicornConfig

        monkeypatch.setenv("GUNICORN_HOST", "127.0.0.1")
        monkeypatch.setenv("GUNICORN_PORT", "9001")
        monkeypatch.setenv("GUNICORN_TIMEOUT", "60")
        monkeypatch.setenv("GUNICORN_RELOAD", "true")
        monkeypatch.setenv("GUNICORN_LOG_LEVEL", "debug")

        cfg = GunicornConfig()
        assert cfg.HOST == "127.0.0.1"
        assert cfg.PORT == 9001
        assert cfg.TIMEOUT == 60
        assert cfg.RELOAD is True
        assert cfg.LOG_LEVEL == "debug"


class TestOpenApiExport:
    """Verify offline OpenAPI schema export CLI."""

    def test_openapi_main_writes_valid_schema_file(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Running camply.server.openapi.main creates parent directories and writes JSON schema."""
        from camply.server import openapi as openapi_mod

        out_file = tmp_path / "nested" / "openapi.json"
        monkeypatch.setattr(
            sys, "argv", ["camply.server.openapi", "--output", str(out_file)]
        )
        openapi_mod.main()

        assert out_file.exists()
        raw = out_file.read_text(encoding="utf-8")
        assert raw.endswith("\n")
        schema = json.loads(raw)
        assert schema["info"]["title"] == app.title
        assert "/api/health" in schema["paths"]


class TestPrometheusMetrics:
    """Verify Prometheus middleware, gauge refresh resilience, and metrics exposition."""

    def test_relay_endpoint_ids_are_omitted_from_telemetry(self) -> None:
        """Keep a fixed relay route label and omit endpoint access log records."""
        path = "/api/push/v1/push/abcdefghijklmnopqrstuvwxyz123456"
        assert (
            _prometheus._resolve_endpoint_label({"path": path}, path)
            == "/api/push/v1/push/:endpoint"
        )
        assert (
            _prometheus._resolve_endpoint_label(
                {"path": "/api/unknown/123"}, "/api/unknown/123"
            )
            == "/unmatched"
        )

        def access_record(url: str) -> logging.LogRecord:
            return logging.LogRecord(
                "uvicorn.access", logging.INFO, __file__, 0, "POST %s", (url,), None
            )

        filter_ = PushRelayAccessFilter()
        assert not filter_.filter(access_record(path))
        assert filter_.filter(access_record("/api/push/v1/register"))
        assert (
            filter_push_error({"request": {"url": f"https://relay.test{path}"}}, {})
            is None
        )
        assert (
            filter_push_error({"request": {"url": "https://relay.test/api/health"}}, {})
            is not None
        )
        assert (
            sample_push_safe_trace(
                {"asgi_scope": {"path": path}, "parent_sampled": True},
                default_sample_rate=0.5,
            )
            == 0.0
        )
        assert (
            sample_push_safe_trace(
                {"asgi_scope": {"path": "/api/health"}}, default_sample_rate=0.5
            )
            == 0.5
        )

    @pytest.mark.asyncio
    async def test_middleware_passes_through_non_http_and_metrics_scopes(self) -> None:
        """Non-HTTP scopes and /metrics requests bypass HTTP counter instrumentation."""
        called: list[str] = []

        async def inner_app(scope: dict[str, Any], receive: Any, send: Any) -> None:
            called.append(f"{scope['type']}:{scope.get('path', '')}")

        mw = _prometheus.PrometheusMiddleware(inner_app)

        with patch.object(_prometheus, "HTTP_REQUESTS_TOTAL") as counter:
            await mw({"type": "lifespan"}, AsyncMock(), AsyncMock())
            await mw(
                {"type": "http", "path": "/metrics", "method": "GET"},
                AsyncMock(),
                AsyncMock(),
            )
            counter.labels.assert_not_called()

        assert called == ["lifespan:", "http:/metrics"]

    def test_get_metrics_response_in_single_and_multiprocess_modes(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Metrics response returns Prometheus text payload in both single-process and multiproc modes."""
        monkeypatch.delenv("PROMETHEUS_MULTIPROC_DIR", raising=False)
        monkeypatch.delenv("CAMPLY_PROMETHEUS_MULTIPROC_DIR", raising=False)
        single = _prometheus.get_metrics_response()
        assert single.media_type == "text/plain; charset=utf-8"
        assert b"camply_http_requests_total" in single.body

        multiproc_dir = tmp_path / "prom"
        multiproc_dir.mkdir()
        monkeypatch.setenv("PROMETHEUS_MULTIPROC_DIR", str(multiproc_dir))
        multi = _prometheus.get_metrics_response()
        assert multi.media_type == "text/plain; charset=utf-8"
        assert isinstance(multi.body, bytes)

    @pytest.mark.asyncio
    async def test_refresh_db_gauges_survives_database_error(self) -> None:
        """Database failures during /metrics scrape are logged rather than breaking the scrape."""
        from camply.db.config import db

        with patch.object(
            type(db),
            "get_session",
            side_effect=RuntimeError("db unreachable"),
        ):
            await _prometheus.refresh_db_gauges()

    @pytest.mark.asyncio
    async def test_refresh_db_gauges_respects_cache_ttl_when_not_forced(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Repeated /metrics scrapes skip DB queries within the cache TTL."""
        from camply.db.config import db

        monkeypatch.setitem(_prometheus._db_gauge_refresh_state, "last", 100.0)
        monkeypatch.setattr(_prometheus.time, "monotonic", lambda: 110.0)
        with patch.object(type(db), "get_session") as mock_session:
            await _prometheus.refresh_db_gauges(force=False)
        mock_session.assert_not_called()

    def test_metrics_http_endpoint_returns_exposition_text(
        self, test_client: TestClient
    ) -> None:
        """GET /metrics refreshes DB gauges and serves Prometheus text output."""
        with patch(
            "camply.server.app.refresh_db_gauges", new_callable=AsyncMock
        ) as mock_refresh:
            response = test_client.get("/metrics")
        assert response.status_code == 200
        assert "text/plain" in response.headers["content-type"]
        assert "camply_http_requests_total" in response.text
        mock_refresh.assert_awaited_once()


class TestAppLifespan:
    """Verify distributed and standalone FastAPI lifespan resource management."""

    @pytest.mark.asyncio
    async def test_lifespan_distributed_mode_is_noop(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Distributed mode lifespan yields without initializing LocalRunner."""
        from camply.server import app as app_mod

        monkeypatch.setattr(
            app_mod.backend_config, "runtime_mode", RuntimeMode.DISTRIBUTED
        )
        entered = False
        async with lifespan(app):
            entered = True
        assert entered

    @pytest.mark.asyncio
    async def test_lifespan_standalone_starts_and_cleans_up_runner_even_on_error(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Standalone lifespan validates, starts LocalRunner, attaches it, and tears down cleanly."""
        from camply.server import app as app_mod
        from camply.server.services import local_operations

        monkeypatch.setattr(
            app_mod.backend_config, "runtime_mode", RuntimeMode.STANDALONE
        )
        fake_runner = MagicMock()
        fake_runner.start = AsyncMock()
        fake_runner.close = AsyncMock()
        fake_db = MagicMock()
        fake_db.open = MagicMock()
        fake_db.close = AsyncMock()

        with (
            patch("camply.server.standalone.validate_standalone") as mock_validate,
            patch("camply.db.config.db", fake_db),
            patch("camply.worker.runtime.LocalRunner", return_value=fake_runner),
        ):
            with pytest.raises(RuntimeError, match="boom"):
                async with lifespan(app):
                    assert local_operations.runner is fake_runner
                    raise RuntimeError("boom")

        mock_validate.assert_called_once()
        fake_db.open.assert_called_once()
        fake_runner.start.assert_awaited_once()
        fake_runner.close.assert_awaited_once()
        fake_db.close.assert_awaited_once()
        assert local_operations.runner is None

    @pytest.mark.anyio
    async def test_distributed_lifespan_opens_and_closes_db(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Distributed backend lifespan owns a single shared database pool."""
        from camply.server import app as app_mod

        monkeypatch.setattr(
            app_mod.backend_config, "runtime_mode", RuntimeMode.DISTRIBUTED
        )
        fake_db = MagicMock()
        fake_db.open = MagicMock()
        fake_db.close = AsyncMock()

        with (
            patch("camply.db.config.db", fake_db),
            patch("camply.worker.runtime.LocalRunner") as mock_runner,
        ):
            async with lifespan(app):
                fake_db.open.assert_called_once()
                mock_runner.assert_not_called()

        fake_db.close.assert_awaited_once()
