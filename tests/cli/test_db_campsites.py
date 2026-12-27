"""CLI tests for ``camply db campsites``."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

from click.testing import CliRunner

from camply.cli.main import cli
from camply.providers.campsite_catalog import CatalogIngestionSummary


def test_db_campsites_json_output_and_limit() -> None:
    """``camply db campsites`` emits summary JSON and respects provider/limit/force."""
    runner = CliRunner()
    fake_provider = MagicMock()
    fake_provider.async_client.aclose = AsyncMock()
    summary = CatalogIngestionSummary(
        status="success",
        providers_processed=1,
        campgrounds_processed=2,
        campgrounds_succeeded=2,
        campgrounds_failed=0,
        campsites_upserted=15,
        campsites_deactivated=1,
        has_more=True,
    )
    with (
        patch.dict(
            "camply.cli.db.PROVIDERS", {1: MagicMock(return_value=fake_provider)}
        ),
        patch(
            "camply.providers.campsite_catalog.ingest_provider_campsites",
            new=AsyncMock(return_value=summary),
        ) as mock_ingest,
    ):
        result = runner.invoke(
            cli,
            [
                "db",
                "campsites",
                "--provider-id",
                "1",
                "--limit",
                "5",
                "--force",
                "--json",
            ],
        )

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload == {
        "status": "success",
        "providers_processed": 1,
        "campgrounds_processed": 2,
        "campgrounds_succeeded": 2,
        "campgrounds_failed": 0,
        "campsites_upserted": 15,
        "campsites_deactivated": 1,
        "has_more": True,
    }
    assert mock_ingest.await_args is not None
    assert mock_ingest.await_args.kwargs["limit"] == 5
    assert mock_ingest.await_args.kwargs["force"] is True
    fake_provider.async_client.aclose.assert_awaited_once()
