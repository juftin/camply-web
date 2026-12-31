"""
Tests for the Celery application configuration and task registration.
"""

from camply.worker.celery_app import celery_app
from camply.worker.config import worker_config
from camply.worker.tasks import heartbeat, ingestion, notifications, scanner  # noqa: F401


class TestCeleryAppConfiguration:
    """Tests for Celery app configuration."""

    def test_app_name(self) -> None:
        """The Celery app should have the correct name."""
        assert celery_app.main == "camply_worker"

    def test_task_serialization(self) -> None:
        """Task serialization should be msgpack with json acceptance."""
        assert celery_app.conf.task_serializer == "msgpack"
        assert celery_app.conf.result_serializer == "msgpack"
        assert "msgpack" in celery_app.conf.accept_content
        assert "json" in celery_app.conf.accept_content

    def test_timezone_config(self) -> None:
        """Timezone should be UTC."""
        assert celery_app.conf.timezone == "UTC"
        assert celery_app.conf.enable_utc is True

    def test_task_settings(self) -> None:
        """Task execution settings should be configured."""
        assert celery_app.conf.task_track_started is True
        assert celery_app.conf.task_acks_late is True
        assert celery_app.conf.task_reject_on_worker_lost is True
        assert celery_app.conf.task_default_retry_delay == 60
        assert celery_app.conf.task_max_retries == 3
        assert celery_app.conf.worker_prefetch_multiplier == 1

    def test_result_expiry(self) -> None:
        """Results should expire after 1 hour."""
        assert celery_app.conf.result_expires == 3600

    def test_broker_url_set(self) -> None:
        """Broker URL should be configured (may be valkey_url)."""
        assert celery_app.conf.broker_url is not None
        assert isinstance(celery_app.conf.broker_url, str)

    def test_result_backend_set(self) -> None:
        """Result backend should be configured."""
        assert celery_app.conf.result_backend is not None
        assert isinstance(celery_app.conf.result_backend, str)


class TestCeleryTaskRegistration:
    """Tests for task module registration."""

    def test_heartbeat_task_registered(self) -> None:
        """The heartbeat schedule_checks task should be registered."""
        task_name = "search.schedule_checks"
        registered_tasks = list(celery_app.tasks.keys())
        assert task_name in registered_tasks

    def test_scanner_task_registered(self) -> None:
        """The scanner check_availability task should be registered."""
        task_name = "search.check_availability"
        registered_tasks = list(celery_app.tasks.keys())
        assert task_name in registered_tasks

    def test_notifications_task_registered(self) -> None:
        """The send_pushover task should be registered."""
        task_name = "notifications.send_pushover"
        registered_tasks = list(celery_app.tasks.keys())
        assert task_name in registered_tasks

    def test_beat_schedule_configured(self) -> None:
        """The beat schedule should include schedule_checks and catalog.sync_all."""
        beat_schedule = celery_app.conf.beat_schedule
        assert beat_schedule is not None
        assert "schedule-availability-checks" in beat_schedule
        assert (
            beat_schedule["schedule-availability-checks"]["task"]
            == "search.schedule_checks"
        )
        assert (
            beat_schedule["schedule-availability-checks"]["schedule"]
            == worker_config.heartbeat_interval
        )
        assert beat_schedule["schedule-availability-checks"]["schedule"] == 300
        assert "sync-provider-catalogs-weekly" in beat_schedule
        assert (
            beat_schedule["sync-provider-catalogs-weekly"]["task"] == "catalog.sync_all"
        )
        assert beat_schedule["sync-provider-catalogs-weekly"][
            "schedule"
        ].day_of_week == {0}
        metadata = beat_schedule["refresh-due-catalog-metadata-daily"]
        assert metadata["task"] == "catalog.refresh_due_metadata"
        assert metadata["schedule"].hour == {1}
        assert metadata["schedule"].day_of_week == set(range(7))

    def test_enrichment_has_no_independent_schedule(self) -> None:
        """Beat drives enrichment through successful catalog syncs."""
        assert not any(
            entry["task"].startswith("catalog.enrich")
            for entry in celery_app.conf.beat_schedule.values()
        )
        assert "catalog.enrich_provider" in celery_app.tasks

    def test_offering_poll_has_no_independent_schedule(self) -> None:
        """Beat lets the heartbeat dispatch the registered poll only when due."""
        assert all(
            entry["task"] != "search.check_offering_windows"
            for entry in celery_app.conf.beat_schedule.values()
        )
        assert "search.check_offering_windows" in celery_app.tasks

    def test_native_push_retention_runs_daily(self) -> None:
        """Beat schedules the registered push retention task once a day."""
        schedule = celery_app.conf.beat_schedule["prune-native-push-daily"]
        assert schedule["task"] == "notifications.prune_native_push"
        assert schedule["schedule"].hour == {0}
        assert schedule["schedule"].minute == {0}
        assert schedule["task"] in celery_app.tasks

    def test_native_push_expiry_reminders_run_daily(self) -> None:
        """Beat schedules one daily pass through the registrations nearing expiry."""
        schedule = celery_app.conf.beat_schedule["remind-native-push-expiry-daily"]
        assert schedule["task"] == "notifications.send_native_push_expiry_reminders"
        assert schedule["schedule"].hour == {0}
        assert schedule["schedule"].minute == {0}
        assert schedule["task"] in celery_app.tasks


class TestCeleryLifecycleSignals:
    """Verify Celery logging configuration and worker_init metrics startup."""

    def test_configure_celery_logging_rebinds_structlog(self) -> None:
        """Celery setup_logging signal configures structlog with stdlib logger factory."""
        from unittest.mock import patch

        from camply.worker import celery_app as celery_mod

        with patch.object(celery_mod.structlog, "configure") as mock_configure:
            celery_mod.configure_celery_logging()
        mock_configure.assert_called_once()
        kwargs = mock_configure.call_args.kwargs
        assert kwargs["cache_logger_on_first_use"] is True
        assert len(kwargs["processors"]) >= 5

    def test_sentry_initializes_on_daemon_signals_only(self) -> None:
        """Sentry is initialized once on worker/beat start, not at import time."""
        from unittest.mock import MagicMock, patch

        from camply.worker import celery_app as celery_mod

        fake_sentry = MagicMock()
        fake_celery_integration = MagicMock()
        with (
            patch.dict(
                "sys.modules",
                {
                    "sentry_sdk": fake_sentry,
                    "sentry_sdk.integrations": MagicMock(),
                    "sentry_sdk.integrations.celery": MagicMock(
                        CeleryIntegration=fake_celery_integration
                    ),
                },
            ),
            patch.object(celery_mod.worker_config, "sentry_dsn", "https://k@o/1"),
            patch.dict(celery_mod._sentry_state, {"initialized": False}),
        ):
            celery_mod._on_celeryd_init()
            celery_mod._on_beat_init()

        fake_sentry.init.assert_called_once()

    def test_on_worker_init_starts_metrics_only_when_port_positive(self) -> None:
        """Worker init starts Prometheus HTTP server iff metrics_port > 0."""
        from unittest.mock import patch

        from camply.worker import celery_app as celery_mod

        with (
            patch.object(celery_mod.worker_config, "metrics_port", 9105),
            patch("camply.worker.metrics.start_metrics_server") as start_srv,
        ):
            celery_mod._on_worker_init()
            start_srv.assert_called_once_with(port=9105)

        with (
            patch.object(celery_mod.worker_config, "metrics_port", 0),
            patch("camply.worker.metrics.start_metrics_server") as start_srv,
        ):
            celery_mod._on_worker_init()
            start_srv.assert_not_called()
