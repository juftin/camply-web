"""Add deleted_identities table and cascade/SET NULL foreign keys for account deletion.

Revision ID: e4f8a9c1b2d3
Revises: d1a967f9320b
Create Date: 2026-12-15 04:50:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op

revision: str = "e4f8a9c1b2d3"
down_revision: str | Sequence[str] | None = "d1a967f9320b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NAMING_CONVENTION = {
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s"
}


def _find_fk_name(
    table_name: str,
    column_name: str,
    *,
    fallback: str,
) -> str:
    """Resolve the live FK constraint name for ``(table_name, column_name)``."""
    if context.is_offline_mode():
        return fallback
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    for fk in inspector.get_foreign_keys(table_name):
        if fk.get("constrained_columns") == [column_name]:
            return fk.get("name") or fallback
    return fallback


def _is_postgresql() -> bool:
    """Return True for live PostgreSQL connections or offline PostgreSQL SQL output."""
    if context.is_offline_mode():
        return context.get_context().dialect.name == "postgresql"
    return op.get_bind().dialect.name == "postgresql"


def upgrade() -> None:
    """Create ``deleted_identities`` and configure cascading user deletion FKs."""
    op.create_table(
        "deleted_identities",
        sa.Column("subject_hash", sa.String(length=64), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("subject_hash"),
    )
    op.create_index(
        op.f("ix_deleted_identities_expires_at"),
        "deleted_identities",
        ["expires_at"],
        unique=False,
    )

    if _is_postgresql():
        audit_fk = _find_fk_name(
            "admin_audit_events",
            "actor_id",
            fallback="admin_audit_events_actor_id_fkey",
        )
        op.drop_constraint(audit_fk, "admin_audit_events", type_="foreignkey")
        op.alter_column(
            "admin_audit_events",
            "actor_id",
            existing_type=sa.UUID(),
            nullable=True,
        )
        op.create_foreign_key(
            "fk_admin_audit_events_actor_id_users",
            "admin_audit_events",
            "users",
            ["actor_id"],
            ["id"],
            ondelete="SET NULL",
        )

        scan_fk = _find_fk_name(
            "user_scans",
            "user_id",
            fallback="user_scans_user_id_fkey",
        )
        op.drop_constraint(scan_fk, "user_scans", type_="foreignkey")
        op.create_foreign_key(
            "fk_user_scans_user_id_users",
            "user_scans",
            "users",
            ["user_id"],
            ["id"],
            ondelete="CASCADE",
        )
        return

    audit_fk = _find_fk_name(
        "admin_audit_events",
        "actor_id",
        fallback="fk_admin_audit_events_actor_id_users",
    )
    with op.batch_alter_table(
        "admin_audit_events",
        recreate="always",
        naming_convention=_NAMING_CONVENTION,
    ) as batch_op:
        batch_op.drop_constraint(audit_fk, type_="foreignkey")
        batch_op.alter_column(
            "actor_id",
            existing_type=sa.UUID(),
            nullable=True,
        )
        batch_op.create_foreign_key(
            "fk_admin_audit_events_actor_id_users",
            "users",
            ["actor_id"],
            ["id"],
            ondelete="SET NULL",
        )

    scan_fk = _find_fk_name(
        "user_scans",
        "user_id",
        fallback="fk_user_scans_user_id_users",
    )
    with op.batch_alter_table(
        "user_scans",
        recreate="always",
        naming_convention=_NAMING_CONVENTION,
    ) as batch_op:
        batch_op.drop_constraint(scan_fk, type_="foreignkey")
        batch_op.create_foreign_key(
            "fk_user_scans_user_id_users",
            "users",
            ["user_id"],
            ["id"],
            ondelete="CASCADE",
        )


def downgrade() -> None:
    """Restore prior FK rules and drop ``deleted_identities`` when no orphaned actors remain."""
    if not context.is_offline_mode():
        null_actors = op.get_bind().scalar(
            sa.text("SELECT count(*) FROM admin_audit_events WHERE actor_id IS NULL")
        )
        if null_actors:
            raise RuntimeError(
                "Audit events from deleted administrators remain; remove or reassign them before downgrade"
            )

    if _is_postgresql():
        scan_fk = _find_fk_name(
            "user_scans",
            "user_id",
            fallback="fk_user_scans_user_id_users",
        )
        op.drop_constraint(scan_fk, "user_scans", type_="foreignkey")
        op.create_foreign_key(
            "user_scans_user_id_fkey",
            "user_scans",
            "users",
            ["user_id"],
            ["id"],
        )

        audit_fk = _find_fk_name(
            "admin_audit_events",
            "actor_id",
            fallback="fk_admin_audit_events_actor_id_users",
        )
        op.drop_constraint(audit_fk, "admin_audit_events", type_="foreignkey")
        op.alter_column(
            "admin_audit_events",
            "actor_id",
            existing_type=sa.UUID(),
            nullable=False,
        )
        op.create_foreign_key(
            "admin_audit_events_actor_id_fkey",
            "admin_audit_events",
            "users",
            ["actor_id"],
            ["id"],
        )
    else:
        scan_fk = _find_fk_name(
            "user_scans",
            "user_id",
            fallback="fk_user_scans_user_id_users",
        )
        with op.batch_alter_table(
            "user_scans",
            recreate="always",
            naming_convention=_NAMING_CONVENTION,
        ) as batch_op:
            batch_op.drop_constraint(scan_fk, type_="foreignkey")
            batch_op.create_foreign_key(
                "fk_user_scans_user_id_users",
                "users",
                ["user_id"],
                ["id"],
            )

        audit_fk = _find_fk_name(
            "admin_audit_events",
            "actor_id",
            fallback="fk_admin_audit_events_actor_id_users",
        )
        with op.batch_alter_table(
            "admin_audit_events",
            recreate="always",
            naming_convention=_NAMING_CONVENTION,
        ) as batch_op:
            batch_op.drop_constraint(audit_fk, type_="foreignkey")
            batch_op.alter_column(
                "actor_id",
                existing_type=sa.UUID(),
                nullable=False,
            )
            batch_op.create_foreign_key(
                "fk_admin_audit_events_actor_id_users",
                "users",
                ["actor_id"],
                ["id"],
            )

    op.drop_index(
        op.f("ix_deleted_identities_expires_at"), table_name="deleted_identities"
    )
    op.drop_table("deleted_identities")
