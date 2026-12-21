"""Tests for worker Prometheus multiprocess metrics lifecycle."""

from __future__ import annotations

import multiprocessing
import os
import subprocess
import sys
from pathlib import Path

import pytest
from prometheus_client.parser import text_string_to_metric_families


@pytest.mark.skipif(
    "fork" not in multiprocessing.get_all_start_methods(),
    reason="Prefork worker multiprocess test requires POSIX fork",
)
def test_importing_celery_app_does_not_wipe_worker_metrics(tmp_path: Path) -> None:
    """Secondary CLI processes (like healthchecks) must not delete live worker .db files."""
    multiproc_dir = tmp_path / "multiproc"
    multiproc_dir.mkdir()
    script = f"""
import multiprocessing
import os
import subprocess
import sys

os.environ["PROMETHEUS_MULTIPROC_DIR"] = ""
os.environ["CAMPLY_PROMETHEUS_MULTIPROC_DIR"] = {str(multiproc_dir)!r}

import camply.worker.metrics as wm

ctx = multiprocessing.get_context("fork")
ready = ctx.Queue()
proceed = ctx.Queue()

def worker_child():
    wm.CELERY_TASKS_TOTAL.labels(task_name="search.schedule_checks", status="success").inc()
    ready.put("first")
    proceed.get()
    wm.CELERY_TASKS_TOTAL.labels(task_name="search.schedule_checks", status="success").inc()
    ready.put("second")

proc = ctx.Process(target=worker_child)
proc.start()
assert ready.get() == "first"

# Simulate a concurrent process importing celery_app (e.g. celery inspect / healthcheck)
subprocess.run([sys.executable, "-c", "import camply.worker.celery_app"], check=True)

proceed.put("go")
assert ready.get() == "second"
proc.join(timeout=5)
assert proc.exitcode == 0

from prometheus_client import CollectorRegistry, generate_latest
from prometheus_client.multiprocess import MultiProcessCollector

reg = CollectorRegistry()
MultiProcessCollector(reg)
sys.stdout.write(generate_latest(reg).decode())
"""
    output = subprocess.check_output([sys.executable, "-c", script], text=True)
    samples = [
        sample
        for family in text_string_to_metric_families(output)
        for sample in family.samples
    ]
    assert any(
        s.name == "camply_celery_tasks_total"
        and s.labels == {"task_name": "search.schedule_checks", "status": "success"}
        and s.value == 2.0
        for s in samples
    ), output


def test_cleanup_stale_multiproc_files_and_shutdown_hook(tmp_path: Path) -> None:
    """Dead PIDs are cleaned on startup and exiting worker children drop live gauges."""
    dead_file = tmp_path / "counter_999999.db"
    live_file = tmp_path / f"counter_{os.getpid()}.db"
    dead_file.write_bytes(b"stale")
    live_file.write_bytes(b"live")
    child_gauge = tmp_path / "gauge_livesum_424242.db"
    child_gauge.write_bytes(b"gauge")

    script = f"""
import os
os.environ["PROMETHEUS_MULTIPROC_DIR"] = {str(tmp_path)!r}
from camply.worker.metrics import _cleanup_stale_multiproc_files, _on_worker_process_shutdown

_cleanup_stale_multiproc_files({str(tmp_path)!r})
_on_worker_process_shutdown(pid=424242)
_on_worker_process_shutdown(pid=424242)
"""
    subprocess.run([sys.executable, "-c", script], check=True)
    assert not dead_file.exists()
    assert live_file.exists()
    assert not child_gauge.exists()


def test_empty_multiproc_env_falls_back_to_in_process_metrics(
    tmp_path: Path,
) -> None:
    """Empty PROMETHEUS_MULTIPROC_DIR must not create .db files in cwd."""
    script = """
import os
os.environ["PROMETHEUS_MULTIPROC_DIR"] = ""
os.environ.pop("CAMPLY_PROMETHEUS_MULTIPROC_DIR", None)
import camply.worker.metrics as wm
wm.TARGETS_DISCOVERED_TOTAL.inc()
assert wm._multiproc_dir is None
assert "PROMETHEUS_MULTIPROC_DIR" not in os.environ
"""
    subprocess.run([sys.executable, "-c", script], cwd=tmp_path, check=True)
    assert list(tmp_path.glob("*.db")) == []


def test_task_prerun_and_postrun_record_duration_and_clear_state() -> None:
    """Task timing signals record duration histograms and drop completed task IDs."""
    from types import SimpleNamespace
    from unittest.mock import patch

    from camply.worker import metrics

    task_id = "timing-task-1"
    with (
        patch.object(metrics, "CELERY_TASKS_TOTAL") as total_counter,
        patch.object(metrics, "CELERY_TASKS_IN_FLIGHT") as in_flight_gauge,
        patch.object(metrics, "CELERY_TASK_DURATION_SECONDS") as duration_hist,
        patch.object(metrics, "CELERY_TASK_QUEUE_WAIT_SECONDS") as queue_wait_hist,
    ):
        headers: dict[str, object] = {}
        metrics._on_before_task_publish(headers=headers)
        assert metrics.ENQUEUED_AT_HEADER in headers

        fake_task = SimpleNamespace(
            name="search.check_availability",
            request=SimpleNamespace(headers=headers),
        )
        metrics._on_task_prerun(task_id=task_id, task=fake_task)
        assert task_id in metrics._task_start_times
        metrics._on_task_postrun(
            task_id=task_id,
            task=fake_task,
            state="SUCCESS",
        )

    assert task_id not in metrics._task_start_times
    total_counter.labels.assert_called_once_with(
        task_name="search.check_availability", status="success"
    )
    in_flight_gauge.labels.assert_called_with(task_name="search.check_availability")
    in_flight_gauge.labels.return_value.inc.assert_called_once()
    in_flight_gauge.labels.return_value.dec.assert_called_once()
    queue_wait_hist.labels.assert_called_once_with(
        task_name="search.check_availability"
    )
    queue_wait_hist.labels.return_value.observe.assert_called_once()
    duration_hist.labels.assert_called_once_with(task_name="search.check_availability")
    duration_hist.labels.return_value.observe.assert_called_once()


def test_queue_length_collector_caches_and_handles_errors() -> None:
    """QueueLengthCollector emits queue lengths, caches within TTL, and tolerates broker errors."""
    from unittest.mock import patch

    from camply.worker.metrics import QueueLengthCollector

    collector = QueueLengthCollector(
        "redis://localhost:6379/0",
        queues=("celery",),
        cache_ttl_seconds=60.0,
    )
    with patch.object(
        collector, "_fetch_queue_lengths", return_value={"celery": 7}
    ) as fetch:
        first = list(collector.collect())
        second = list(collector.collect())
        assert fetch.call_count == 1
        assert first[0].name == "camply_celery_queue_length"
        assert first[0].samples[0].labels == {"queue": "celery"}
        assert first[0].samples[0].value == 7.0
        assert second[0].samples[0].value == 7.0

    failing_collector = QueueLengthCollector(
        "redis://localhost:6379/0",
        queues=("celery",),
        cache_ttl_seconds=0.0,
    )
    with patch.object(
        failing_collector, "_fetch_queue_lengths", side_effect=OSError("broker down")
    ):
        families = list(failing_collector.collect())
        assert families[0].name == "camply_celery_queue_length"
        assert families[0].samples == []


def test_is_pid_alive_and_cleanup_stale_multiproc_files_in_process(
    tmp_path: Path,
) -> None:
    """Stale cleanup ignores non-.db/malformed/alive files and deletes only dead PIDs."""
    from unittest.mock import patch

    from camply.worker import metrics

    assert metrics._is_pid_alive(os.getpid()) is True
    with patch.object(metrics.os, "kill", side_effect=ProcessLookupError):
        assert metrics._is_pid_alive(999999) is False
    with patch.object(metrics.os, "kill", side_effect=PermissionError):
        assert metrics._is_pid_alive(1) is True

    ignored_txt = tmp_path / "readme.txt"
    ignored_bad = tmp_path / "counter_notapid.db"
    ignored_zero = tmp_path / "counter_0.db"
    live_file = tmp_path / f"counter_{os.getpid()}.db"
    dead_file = tmp_path / "counter_987654.db"
    dead_unremovable = tmp_path / "counter_987655.db"
    for path in (
        ignored_txt,
        ignored_bad,
        ignored_zero,
        live_file,
        dead_file,
        dead_unremovable,
    ):
        path.write_bytes(b"data")

    real_remove = os.remove

    def flaky_remove(path: str) -> None:
        if path.endswith("987655.db"):
            raise OSError("already removed")
        real_remove(path)

    with (
        patch.object(metrics, "_is_pid_alive", side_effect=lambda p: p == os.getpid()),
        patch.object(metrics.os, "remove", side_effect=flaky_remove),
    ):
        metrics._cleanup_stale_multiproc_files(str(tmp_path))

    assert ignored_txt.exists()
    assert ignored_bad.exists()
    assert ignored_zero.exists()
    assert live_file.exists()
    assert not dead_file.exists()


def test_shutdown_hook_and_start_metrics_server_modes(tmp_path: Path) -> None:
    """Shutdown hook marks dead PIDs and metrics server supports single, multiproc, and error paths."""
    from unittest.mock import patch

    from camply.worker import metrics

    # Shutdown hook calls mark_process_dead and tolerates OSError
    with (
        patch.object(metrics, "_multiproc_dir", str(tmp_path)),
        patch.object(metrics.multiprocess, "mark_process_dead") as mark_dead,
    ):
        metrics._on_worker_process_shutdown(pid=4321)
        mark_dead.assert_called_once_with(4321, path=str(tmp_path))

        mark_dead.side_effect = OSError("race")
        metrics._on_worker_process_shutdown(pid=4321)

    # Single-process start_metrics_server
    with (
        patch.object(metrics, "_multiproc_dir", None),
        patch.object(metrics.prometheus_client, "start_http_server") as start_http,
    ):
        metrics.start_metrics_server(port=8123)
        start_http.assert_called_once_with(8123, addr="0.0.0.0")

    # Multiprocess start_metrics_server cleans stale files and uses MultiProcessCollector
    with (
        patch.object(metrics, "_multiproc_dir", str(tmp_path)),
        patch.object(metrics, "_cleanup_stale_multiproc_files") as cleanup,
        patch.object(metrics, "MultiProcessCollector") as mp_collector,
        patch.object(metrics.prometheus_client, "start_http_server") as start_http,
    ):
        metrics.start_metrics_server(port=8124)
        cleanup.assert_called_once_with(str(tmp_path))
        mp_collector.assert_called_once()
        assert start_http.call_args.args == (8124,)
        assert start_http.call_args.kwargs["addr"] == "0.0.0.0"
        assert "registry" in start_http.call_args.kwargs

    # Bind failure is logged without crashing worker startup
    with (
        patch.object(metrics, "_multiproc_dir", None),
        patch.object(
            metrics.prometheus_client,
            "start_http_server",
            side_effect=OSError("address in use"),
        ),
    ):
        metrics.start_metrics_server(port=8125)


def test_provider_transport_observer_metrics_and_low_cardinality_labels(
    tmp_path: Path,
) -> None:
    """Worker metrics observer records cooldown waits with low-cardinality labels."""
    script = """
import os
os.environ["PROMETHEUS_MULTIPROC_DIR"] = ""
os.environ.pop("CAMPLY_PROMETHEUS_MULTIPROC_DIR", None)

import camply.worker.metrics as wm
from prometheus_client import REGISTRY, generate_latest
from prometheus_client.parser import text_string_to_metric_families
from camply.providers.transport_config import TransportEvent, emit_transport_event

emit_transport_event(
    TransportEvent(
        kind="cooldown_wait",
        provider="RecreationGovProvider",
        reason="429",
        delay_seconds=1.5,
    )
)
payload = generate_latest(REGISTRY).decode()

samples = [
    sample
    for family in text_string_to_metric_families(payload)
    for sample in family.samples
]
assert any(
    s.name == "camply_provider_cooldown_waits_total"
    and s.labels == {"provider": "RecreationGovProvider", "reason": "429"}
    and s.value >= 1.0
    for s in samples
), payload
assert any(
    s.name == "camply_provider_cooldown_wait_seconds_count"
    and s.labels == {"provider": "RecreationGovProvider"}
    and s.value >= 1.0
    for s in samples
), payload
"""
    subprocess.run([sys.executable, "-c", script], cwd=tmp_path, check=True)
