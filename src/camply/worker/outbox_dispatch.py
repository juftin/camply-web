"""Coalesce distributed wake-ups for the durable notification outboxes."""

import datetime as dt
import math
import uuid
from typing import Literal

import redis
import structlog

from camply.worker.celery_app import celery_app
from camply.worker.config import worker_config

logger = structlog.get_logger(__name__)
OutboxTask = Literal[
    "notifications.send_area_alerts", "notifications.send_offering_alerts"
]
# Older workers can ignore this header during a rolling upgrade.
WAKE_TOKEN_HEADER = "camply_outbox_wake_token"

_RESERVE_EARLIER = """
local current = redis.call("GET", KEYS[1])
if current and tonumber(string.match(current, "^%d+")) <= tonumber(ARGV[1]) then
    return 0
end
redis.call("SET", KEYS[1], ARGV[1] .. ":" .. ARGV[2], "EX", ARGV[3])
return 1
"""
_TAKE_RESERVATION = """
local current = redis.call("GET", KEYS[1])
if current and string.match(current, ":(.+)$") == ARGV[1] then
    return redis.call("DEL", KEYS[1])
end
return 0
"""


def _client() -> redis.Redis:
    """Use the worker's Valkey and bound the cost of unavailable coordination."""
    return redis.Redis.from_url(
        worker_config.valkey_url, socket_timeout=0.25, socket_connect_timeout=0.25
    )


def _key(task: OutboxTask) -> str:
    """Keep reservations independent for area and offering delivery."""
    return f"camply:outbox:wakeup:{task}"


def accept_outbox_wakeup(task: OutboxTask, token: str | None) -> bool:
    """Allow legacy messages and discard messages superseded by an earlier one."""
    if token is None:
        return True
    try:
        with _client() as client:
            return bool(client.eval(_TAKE_RESERVATION, 1, _key(task), token))
    except redis.RedisError:
        logger.debug("Outbox wake-up coordination unavailable", task=task)
        return True


def schedule_outbox(task: OutboxTask, *, due: dt.datetime | None = None) -> None:
    """Enqueue at most one pending wake-up unless newer work needs an earlier one."""
    now = dt.datetime.now(dt.UTC)
    if due is not None and due.tzinfo is None:
        due = due.replace(tzinfo=dt.UTC)
    due = max(due, now) if due is not None else now
    options = {"eta": due} if due > now else {}
    token = uuid.uuid4().hex
    try:
        with _client() as client:
            reserved = client.eval(
                _RESERVE_EARLIER,
                1,
                _key(task),
                int(due.timestamp() * 1000),
                token,
                math.ceil((due - now).total_seconds()) + 120,
            )
    except redis.RedisError:
        logger.debug("Outbox wake-up coordination unavailable", task=task)
        celery_app.send_task(name=task, queue="celery", **options)
        return
    if not reserved:
        return
    try:
        celery_app.send_task(
            name=task, queue="celery", headers={WAKE_TOKEN_HEADER: token}, **options
        )
    except Exception:
        accept_outbox_wakeup(task, token)
        raise
