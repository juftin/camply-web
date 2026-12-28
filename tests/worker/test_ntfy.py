"""ntfy publishing and durable per-channel delivery."""

import datetime as dt
from unittest.mock import AsyncMock, patch

import httpx2
import pytest
from sqlalchemy import select

from camply.db.config import DatabaseConfig
from camply.db.models import NotificationOutbox, UniqueTarget, User, UserScan
from camply.db.notification_config import ntfy_config as ntfy_defaults
from camply.worker.engine.notifications import send_notification
from camply.worker.engine.scanner import check_target
from camply.worker.notifications.base import NotificationDTO
from camply.worker.notifications.ntfy import NtfyProvider
from camply.worker.outbox import deliver_next

from .test_outbox import fake_provider


@pytest.mark.anyio
@pytest.mark.parametrize("accepted", [True, False])
async def test_publish_custom_server(accepted: bool) -> None:
    """Preserve path prefixes, Unicode and optional auth; validate acceptance."""
    client = AsyncMock()
    client.post.return_value = httpx2.Response(
        200,
        json={
            "id": "synthetic",
            "topic": "camply-test",
            "event": "message" if accepted else "keepalive",
        },
        request=httpx2.Request("POST", "https://push.example.test/prefix/"),
    )
    payload = NotificationDTO(
        park_name="Park",
        campsite_name="Site",
        start_date=dt.date(2027, 1, 1),
        end_date=dt.date(2027, 1, 3),
        title="Campsite ⛺",
        message="Two nights",
        booking_url="https://example.test/results",
    )
    provider = NtfyProvider(client)
    assert provider.provider_id == "ntfy"
    assert (
        await provider.send_accepted(
            {
                "topic": "camply-test",
                "server_url": "https://push.example.test/prefix/",
                "subscription_url": "https://public.example.test/subscribe",
                "access_token": "synthetic",
            },
            payload,
        )
        is accepted
    )
    kwargs = client.post.call_args.kwargs
    assert kwargs["url"] == "https://push.example.test/prefix/"
    assert kwargs["headers"] == {"Authorization": "Bearer synthetic"}
    assert kwargs["json"]["title"] == payload.title
    assert kwargs["json"]["click"] == payload.booking_url
    assert kwargs["follow_redirects"] is False


@pytest.mark.anyio
@pytest.mark.parametrize("custom_server", [None, "https://custom.example.test/push"])
async def test_durable_selected_provider_and_switch(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
    monkeypatch: pytest.MonkeyPatch,
    custom_server: str | None,
) -> None:
    """Only the selected provider sends, and switching cancels old pending delivery."""
    database, target, scan = local_data
    monkeypatch.setattr(
        ntfy_defaults, "subscription_url", "https://public.example.test"
    )
    monkeypatch.setattr(ntfy_defaults, "publish_url", "http://ntfy.internal/push")
    async with database.get_session() as session:
        user = await session.get(User, scan.user_id)
        assert user is not None
        user.notification_provider = "ntfy"
        user.ntfy_server_url = custom_server
        user.ntfy_access_token = "synthetic"
        topic = user.ntfy_topic
        await session.commit()
    await check_target(
        str(target.id),
        sessions=database.get_session,
        registry={1: fake_provider(target)},
        persistent=True,
    )
    async with database.get_session() as session:
        rows = (await session.scalars(select(NotificationOutbox))).all()
        assert {row.channel for row in rows} == {"ntfy"}
        assert all("synthetic" not in str(row.payload) for row in rows)
    pushover = AsyncMock(return_value=True)
    with patch.object(NtfyProvider, "send_accepted", new_callable=AsyncMock) as ntfy:
        ntfy.side_effect = httpx2.ConnectError("synthetic")
        outcomes = [await deliver_next(database, send=pushover)]
        assert {item["outcome"] for item in outcomes if item} == {"retry"}
        assert ntfy.call_args.args[0] == {
            "topic": topic,
            "server_url": custom_server or "http://ntfy.internal/push",
            "access_token": "synthetic",
        }
    pushover.assert_not_awaited()
    async with database.get_session() as session:
        user = await session.get(User, scan.user_id)
        assert user is not None
        user.notification_provider = "pushover"
        row = await session.scalar(
            select(NotificationOutbox).where(NotificationOutbox.channel == "ntfy")
        )
        assert row is not None
        row.next_attempt_at = row.created_at
        await session.commit()
    with patch.object(NtfyProvider, "send_accepted", new_callable=AsyncMock) as ntfy:
        outcome = await deliver_next(database)
        assert outcome and outcome["outcome"] == "skipped"
        ntfy.assert_not_awaited()


@pytest.mark.anyio
@pytest.mark.parametrize("publish_url", [None, "http://ntfy.internal/push"])
async def test_distributed_ntfy_without_pushover(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
    monkeypatch: pytest.MonkeyPatch,
    publish_url: str | None,
) -> None:
    """ntfy needs no Pushover key and rechecks provider choice before each attempt."""
    database, _, scan = local_data
    monkeypatch.setattr(
        ntfy_defaults, "subscription_url", "https://public.example.test"
    )
    monkeypatch.setattr(ntfy_defaults, "publish_url", publish_url)
    async with database.get_session() as session:
        user = await session.get(User, scan.user_id)
        assert user is not None
        user.notification_provider = "ntfy"
        user.pushover_token = None
        await session.commit()
    today = dt.datetime.now(dt.timezone.utc).date()
    payload = NotificationDTO(
        park_name="Park",
        campsite_name="Site",
        start_date=today,
        end_date=today + dt.timedelta(days=2),
        title="Alert",
        message="Opening",
        booking_url="https://example.test",
        metadata={
            "campsite_id": "synthetic-site",
            "campsite_type": "TENT",
            "is_electric": False,
            "available_dates": [
                today.isoformat(),
                (today + dt.timedelta(days=1)).isoformat(),
            ],
        },
    ).model_dump(mode="json")
    with patch.object(NtfyProvider, "send_alert", new_callable=AsyncMock) as send:
        result = await send_notification(
            str(scan.user_id),
            payload,
            str(scan.id),
            sessions=database.get_session,
            channel="ntfy",
        )
        assert result["status"] == "success"
        send.assert_awaited_once()
        assert send.call_args.kwargs["user_config"]["server_url"] == (
            publish_url or "https://public.example.test"
        )
        result = await send_notification(
            str(scan.user_id),
            payload,
            str(scan.id),
            sessions=database.get_session,
        )
        assert result["reason"] == "provider_changed"
        send.assert_awaited_once()
        async with database.get_session() as session:
            user = await session.get(User, scan.user_id)
            assert user is not None
            user.scanning_enabled = False
            await session.commit()
        result = await send_notification(
            str(scan.user_id),
            payload,
            str(scan.id),
            sessions=database.get_session,
            channel="ntfy",
        )
        assert result["reason"] == "user_suspended"
        send.assert_awaited_once()


@pytest.mark.anyio
async def test_test_message_has_no_booking_link() -> None:
    """A settings test must not create a broken booking link on an API-only server."""
    client = AsyncMock()
    client.post.return_value = httpx2.Response(
        200,
        json={"id": "synthetic", "topic": "test", "event": "message"},
        request=httpx2.Request("POST", "https://example.test/"),
    )
    payload = NotificationDTO(
        title="Test",
        message="Test",
        booking_url="",
        park_name="Test",
        campsite_name="Test",
        start_date=dt.date(2026, 1, 1),
        end_date=dt.date(2026, 1, 2),
    )
    assert await NtfyProvider(client).send_accepted(
        {"topic": "test", "server_url": "https://example.test"}, payload
    )
    assert "click" not in client.post.call_args.kwargs["json"]


@pytest.mark.anyio
async def test_multi_provider_outbox_enqueues_and_skips_paused_channel_independently(
    local_data: tuple[DatabaseConfig, UniqueTarget, UserScan],
) -> None:
    """One detection writes independent outbox rows per channel; pausing one leaves others active."""
    database, target, scan = local_data
    async with database.get_session() as session:
        user = await session.get(User, scan.user_id)
        assert user is not None
        user.notification_providers = ["ntfy", "pushover"]
        await session.commit()

    await check_target(
        str(target.id),
        sessions=database.get_session,
        registry={1: fake_provider(target)},
        persistent=True,
    )
    async with database.get_session() as session:
        rows = (
            await session.scalars(
                select(NotificationOutbox).order_by(NotificationOutbox.channel)
            )
        ).all()
        assert [row.channel for row in rows] == ["ntfy", "pushover"]
        # Pause only ntfy before delivery begins.
        user = await session.get(User, scan.user_id)
        assert user is not None
        user.notification_providers = ["pushover"]
        await session.commit()

    pushover_send = AsyncMock(return_value=True)
    outcomes = []
    with patch.object(
        NtfyProvider, "send_accepted", new_callable=AsyncMock, return_value=True
    ) as ntfy_send:
        while (res := await deliver_next(database, send=pushover_send)) is not None:
            outcomes.append(res["outcome"])

    assert sorted(outcomes) == ["skipped", "success"]
    ntfy_send.assert_not_awaited()
    pushover_send.assert_awaited_once()


@pytest.mark.anyio
@pytest.mark.parametrize(
    "blocked_ip",
    [
        "127.0.0.1",
        "10.0.0.5",
        "169.254.169.254",
        "::1",
        "::ffff:127.0.0.1",
        "64:ff9b::127.0.0.1",
        "64:ff9b::169.254.169.254",
    ],
)
async def test_ntfy_blocks_private_and_metadata_destinations(
    monkeypatch: pytest.MonkeyPatch, blocked_ip: str
) -> None:
    """Custom ntfy URLs resolving to non-global or NAT64-reserved IPs are rejected."""
    import socket
    from ipaddress import ip_network

    from camply.notifications.ntfy import NtfyDestinationError, resolve_ntfy_addresses

    class _FakeLoop:
        async def getaddrinfo(
            self, host: str, port: int, type: int = 0
        ) -> list[tuple[int, int, int, str, tuple[str, int]]]:
            return [
                (
                    socket.AF_INET6 if ":" in blocked_ip else socket.AF_INET,
                    type,
                    0,
                    "",
                    (blocked_ip, port),
                )
            ]

    monkeypatch.setattr(ntfy_defaults, "allowed_private_networks", [])
    monkeypatch.setattr(
        "camply.notifications._ssrf.asyncio.get_running_loop", _FakeLoop
    )

    with pytest.raises(NtfyDestinationError):
        await resolve_ntfy_addresses(httpx2.URL("https://ntfy.evil.test/"))

    if blocked_ip == "10.0.0.5":
        monkeypatch.setattr(
            ntfy_defaults, "allowed_private_networks", [ip_network("10.0.0.0/8")]
        )
        assert await resolve_ntfy_addresses(httpx2.URL("http://ntfy.internal/")) == (
            "10.0.0.5",
        )


@pytest.mark.anyio
async def test_ntfy_allows_operator_publish_url_without_dns_pinning(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Operator-configured CAMPLY_NTFY_PUBLISH_URL bypasses custom-server blocking."""
    from camply.notifications.ntfy import _is_operator_publish_url

    monkeypatch.setattr(ntfy_defaults, "publish_url", "http://ntfy.internal:80/")
    assert _is_operator_publish_url("http://ntfy.internal:80") is True
    assert _is_operator_publish_url("http://127.0.0.1:80") is False


@pytest.mark.anyio
async def test_ntfy_allow_private_destinations_only_when_opted_in(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Local CLI opt-in skips DNS pinning while default providers still reject loopback."""
    import socket

    from camply.notifications.ntfy import NtfyDestinationError

    payload = NotificationDTO(
        title="Test",
        message="Test",
        booking_url="",
        park_name="Test",
        campsite_name="Test",
        start_date=dt.date(2026, 1, 1),
        end_date=dt.date(2026, 1, 2),
    )

    class _LoopbackResolver:
        async def getaddrinfo(
            self, host: str, port: int, type: int = 0
        ) -> list[tuple[int, int, int, str, tuple[str, int]]]:
            return [(socket.AF_INET, type, 0, "", ("127.0.0.1", port))]

    monkeypatch.setattr(ntfy_defaults, "allowed_private_networks", [])
    monkeypatch.setattr(ntfy_defaults, "publish_url", None)
    monkeypatch.setattr(
        "camply.notifications._ssrf.asyncio.get_running_loop", _LoopbackResolver
    )

    with pytest.raises(NtfyDestinationError):
        await NtfyProvider().send_accepted(
            {"topic": "test", "server_url": "http://127.0.0.1:8080"},
            payload,
        )

    post_mock = AsyncMock(
        return_value=httpx2.Response(
            200,
            json={"id": "synthetic", "topic": "test", "event": "message"},
            request=httpx2.Request("POST", "http://127.0.0.1:8080/"),
        )
    )
    resolve_mock = AsyncMock(
        side_effect=AssertionError("resolve_ntfy_addresses should not be called")
    )
    monkeypatch.setattr(
        "camply.notifications.ntfy.resolve_ntfy_addresses", resolve_mock
    )
    monkeypatch.setattr(httpx2.AsyncClient, "post", post_mock)

    assert (
        await NtfyProvider(allow_private_destinations=True).send_accepted(
            {"topic": "test", "server_url": "http://127.0.0.1:8080"},
            payload,
        )
        is True
    )
    resolve_mock.assert_not_awaited()
    post_mock.assert_awaited_once()


@pytest.mark.anyio
async def test_ntfy_post_pinned_handles_chunked_200_and_http_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """_post_pinned reads chunked bodies before closing transport and sets request."""
    import asyncio
    import json
    from ipaddress import ip_network

    seen_hosts: list[str] = []
    status_code = 200

    async def handle_client(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        raw_head = await reader.readuntil(b"\r\n\r\n")
        for line in raw_head.decode("latin-1").split("\r\n"):
            if line.lower().startswith("host:"):
                seen_hosts.append(line.split(":", 1)[1].strip())
            if line.lower().startswith("content-length:"):
                length = int(line.split(":", 1)[1].strip())
                await reader.readexactly(length)
        payload = json.dumps(
            {"id": "pinned-1", "topic": "test", "event": "message"}
        ).encode("utf-8")
        first, second = payload[:16], payload[16:]
        reason = "OK" if status_code == 200 else "Internal Server Error"
        writer.write(
            f"HTTP/1.1 {status_code} {reason}\r\n"
            "Content-Type: application/json\r\n"
            "Transfer-Encoding: chunked\r\n"
            "Connection: close\r\n\r\n".encode("latin-1")
        )
        writer.write(f"{len(first):x}\r\n".encode("latin-1") + first + b"\r\n")
        await writer.drain()
        await asyncio.sleep(0.01)
        writer.write(
            f"{len(second):x}\r\n".encode("latin-1") + second + b"\r\n0\r\n\r\n"
        )
        await writer.drain()
        writer.close()
        await writer.wait_closed()

    server = await asyncio.start_server(handle_client, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    monkeypatch.setattr(
        ntfy_defaults, "allowed_private_networks", [ip_network("127.0.0.0/8")]
    )
    monkeypatch.setattr(ntfy_defaults, "publish_url", None)
    monkeypatch.setattr(
        "camply.notifications.ntfy.resolve_ntfy_addresses",
        AsyncMock(return_value=("127.0.0.1",)),
    )
    payload = NotificationDTO(
        title="Pinned",
        message="Hello",
        booking_url="",
        park_name="Park",
        campsite_name="Site",
        start_date=dt.date(2026, 1, 1),
        end_date=dt.date(2026, 1, 2),
    )

    async with server:
        accepted = await NtfyProvider().send_accepted(
            {"topic": "test", "server_url": f"http://localhost:{port}"},
            payload,
        )
        assert accepted is True
        assert seen_hosts[-1] == f"localhost:{port}"

        status_code = 500
        with pytest.raises(httpx2.HTTPStatusError):
            await NtfyProvider().send_accepted(
                {"topic": "test", "server_url": f"http://localhost:{port}"},
                payload,
            )
