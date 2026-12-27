"""Verify additive Web Push migration upgrade, downgrade, and re-upgrade on SQLite."""

from pathlib import Path

import sqlalchemy as sa
from alembic import command

from camply.db.config import DatabaseConfig
from camply.db.migration import get_alembic_config


def test_web_push_migration_round_trip(tmp_path: Path) -> None:
    """Upgrade to head, insert Web Push rows, downgrade cleanly, and re-upgrade."""
    db_path = tmp_path / "web_push_migration.sqlite"
    config = get_alembic_config(DatabaseConfig(HOST=f"/{db_path}"))

    command.upgrade(config, "a1c3e5f7b9d2")
    command.upgrade(config, "c7e4f9a2d813")

    engine = sa.create_engine(f"sqlite:///{db_path}")
    try:
        with engine.begin() as conn:
            tables = set(sa.inspect(conn).get_table_names())
            assert "web_push_vapid_keys" in tables
            assert "web_push_subscriptions" in tables

            conn.execute(
                sa.text(
                    "INSERT INTO users (id, email, is_admin, is_early_access_user, scanning_enabled, notification_provider, ntfy_topic) "
                    "VALUES ('11111111111111111111111111111111', 'wp@example.test', 0, 1, 1, 'web_push', 'camply-wp1')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO web_push_vapid_keys (id, public_key, private_key, subject) "
                    "VALUES (1, 'pub', 'priv', 'mailto:admin@camply.local')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO web_push_subscriptions (id, user_id, endpoint, p256dh, auth) "
                    "VALUES ('22222222222222222222222222222222', '11111111111111111111111111111111', 'https://push.example.test/1', 'p', 'a')"
                )
            )

        command.downgrade(config, "a1c3e5f7b9d2")
        with engine.connect() as conn:
            tables = set(sa.inspect(conn).get_table_names())
            assert "web_push_vapid_keys" not in tables
            assert "web_push_subscriptions" not in tables
            provider = conn.execute(
                sa.text(
                    "SELECT notification_provider FROM users WHERE email = 'wp@example.test'"
                )
            ).scalar_one()
            assert provider == "pushover"

        command.upgrade(config, "head")
        with engine.connect() as conn:
            tables = set(sa.inspect(conn).get_table_names())
            assert "web_push_vapid_keys" in tables
            assert "web_push_subscriptions" in tables
    finally:
        engine.dispose()
