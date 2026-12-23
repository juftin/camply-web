"""Support multiple simultaneous notification providers per user and per outbox detection.

Revision ID: c9e3a5b7d102
Revises: b4d8e2c6a910
Create Date: 2026-12-23 22:30:00.000000+00:00
"""

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op

revision: str = "c9e3a5b7d102"
down_revision: str | Sequence[str] | None = "b4d8e2c6a910"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_UQ_NEW = "uq_notification_outbox_delivery"
_NAMING_CONVENTION = {"uq": "uq_%(table_name)s_%(column_0_N_name)s"}
_OUTBOX_CHECK_CONSTRAINTS = (
    sa.CheckConstraint(
        "attempt_count >= 0 AND attempt_count <= 4",
        name="ck_notification_outbox_attempt_count",
    ),
    sa.CheckConstraint(
        "status IN ('pending', 'sending', 'retry', 'sent', 'skipped', 'failed')",
        name="ck_notification_outbox_status",
    ),
    sa.CheckConstraint(
        "status NOT IN ('sent', 'skipped', 'failed') OR finished_at IS NOT NULL",
        name="ck_notification_outbox_finished_at",
    ),
)


def _is_postgresql() -> bool:
    """Return True for live PostgreSQL connections or offline PostgreSQL SQL output."""
    if context.is_offline_mode():
        return context.get_context().dialect.name == "postgresql"
    return op.get_bind().dialect.name == "postgresql"


def _find_outbox_uq_name(expected_columns: tuple[str, ...]) -> str | None:
    """Find the unique constraint matching ``expected_columns`` on ``notification_outbox``."""
    if context.is_offline_mode():
        return None
    inspector = sa.inspect(op.get_bind())
    for constraint in inspector.get_unique_constraints("notification_outbox"):
        cols = tuple(constraint.get("column_names") or ())
        if cols == expected_columns:
            return constraint.get("name")
    return None


def _backfill_providers_json() -> None:
    """Populate ``users.notification_providers`` from legacy single-provider settings."""
    if context.is_offline_mode():
        return
    connection = op.get_bind()
    rows = connection.execute(
        sa.text("SELECT id, notification_provider, pushover_token FROM users")
    ).all()
    for user_id, legacy_provider, pushover_token in rows:
        if legacy_provider in {"web_push", "ntfy"}:
            providers = [legacy_provider]
        elif (
            legacy_provider == "pushover"
            and isinstance(pushover_token, str)
            and pushover_token.strip()
        ):
            providers = ["pushover"]
        else:
            providers = []
        connection.execute(
            sa.text(
                "UPDATE users SET notification_providers = :providers WHERE id = :id"
            ),
            {"providers": json.dumps(providers), "id": user_id},
        )


def _restore_legacy_provider() -> None:
    """Populate ``users.notification_provider`` from the first enabled provider."""
    if context.is_offline_mode():
        return
    connection = op.get_bind()
    rows = connection.execute(
        sa.text("SELECT id, notification_providers FROM users")
    ).all()
    for user_id, raw_providers in rows:
        providers = (
            json.loads(raw_providers)
            if isinstance(raw_providers, str)
            else raw_providers
        )
        primary = (
            providers[0]
            if isinstance(providers, list)
            and providers
            and providers[0] in {"web_push", "ntfy", "pushover"}
            else "pushover"
        )
        connection.execute(
            sa.text(
                "UPDATE users SET notification_provider = :provider WHERE id = :id"
            ),
            {"provider": primary, "id": user_id},
        )


def _deduplicate_outbox_for_downgrade() -> None:
    """Keep only one row per ``(detection_id, scan_id, delivery_key)`` before restoring 3-col UQ."""
    if context.is_offline_mode():
        return
    connection = op.get_bind()
    seen: set[tuple[object, object, object]] = set()
    duplicate_ids: list[object] = []
    for row_id, detection_id, scan_id, delivery_key in connection.execute(
        sa.text(
            "SELECT id, detection_id, scan_id, delivery_key "
            "FROM notification_outbox ORDER BY id"
        )
    ).all():
        key = (detection_id, scan_id, delivery_key)
        if key in seen:
            duplicate_ids.append(row_id)
        else:
            seen.add(key)
    for row_id in duplicate_ids:
        connection.execute(
            sa.text("DELETE FROM notification_outbox WHERE id = :id"),
            {"id": row_id},
        )


def upgrade() -> None:
    """Migrate ``users`` to JSON ``notification_providers`` and widen outbox uniqueness."""
    with op.batch_alter_table("users") as batch_op:
        batch_op.add_column(
            sa.Column(
                "notification_providers",
                sa.JSON(),
                nullable=False,
                server_default=sa.text("'[]'"),
            )
        )
    _backfill_providers_json()
    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_column("notification_provider")

    old_uq = _find_outbox_uq_name(("detection_id", "scan_id", "delivery_key"))
    if _is_postgresql():
        if old_uq:
            op.drop_constraint(old_uq, "notification_outbox", type_="unique")
        op.create_unique_constraint(
            _UQ_NEW,
            "notification_outbox",
            ["detection_id", "scan_id", "channel", "delivery_key"],
        )
        return

    with op.batch_alter_table(
        "notification_outbox",
        recreate="always",
        naming_convention=_NAMING_CONVENTION,
        table_args=_OUTBOX_CHECK_CONSTRAINTS,
    ) as batch_op:
        batch_op.drop_constraint(
            old_uq or "uq_notification_outbox_detection_id_scan_id_delivery_key",
            type_="unique",
        )
        batch_op.create_unique_constraint(
            _UQ_NEW,
            ["detection_id", "scan_id", "channel", "delivery_key"],
        )


def downgrade() -> None:
    """Restore singular ``users.notification_provider`` and 3-column outbox uniqueness."""
    with op.batch_alter_table("users") as batch_op:
        batch_op.add_column(
            sa.Column(
                "notification_provider",
                sa.String(length=16),
                nullable=False,
                server_default="pushover",
            )
        )
    _restore_legacy_provider()
    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_column("notification_providers")

    _deduplicate_outbox_for_downgrade()
    new_uq = (
        _find_outbox_uq_name(("detection_id", "scan_id", "channel", "delivery_key"))
        or _UQ_NEW
    )
    if _is_postgresql():
        op.drop_constraint(new_uq, "notification_outbox", type_="unique")
        op.create_unique_constraint(
            "uq_notification_outbox_detection_id_scan_id_delivery_key",
            "notification_outbox",
            ["detection_id", "scan_id", "delivery_key"],
        )
        return

    with op.batch_alter_table(
        "notification_outbox",
        recreate="always",
        naming_convention=_NAMING_CONVENTION,
        table_args=_OUTBOX_CHECK_CONSTRAINTS,
    ) as batch_op:
        batch_op.drop_constraint(new_uq, type_="unique")
        batch_op.create_unique_constraint(
            "uq_notification_outbox_detection_id_scan_id_delivery_key",
            ["detection_id", "scan_id", "delivery_key"],
        )
