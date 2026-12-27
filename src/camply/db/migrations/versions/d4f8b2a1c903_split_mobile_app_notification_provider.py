"""Split mobile_app into its own notification provider entry.

Revision ID: d4f8b2a1c903
Revises: c9e3a5b7d102
Create Date: 2026-12-24 03:05:00.000000

"""

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d4f8b2a1c903"
down_revision: str | Sequence[str] | None = "c9e3a5b7d102"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ORDER = ("mobile_app", "web_push", "ntfy", "pushover")


def _parse_providers(raw: object) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        parsed = json.loads(raw)
    elif isinstance(raw, list):
        parsed = raw
    else:
        return []
    return [str(item) for item in parsed if isinstance(item, str)]


def upgrade() -> None:
    """Enable ``mobile_app`` for users with active native subscriptions and ``web_push`` enabled."""
    bind = op.get_bind()
    native_user_ids = {
        str(row[0])
        for row in bind.execute(
            sa.text(
                "SELECT DISTINCT user_id FROM web_push_subscriptions "
                "WHERE expired_at IS NULL AND client_type = 'mobile_app'"
            )
        ).fetchall()
    }
    if not native_user_ids:
        return
    rows = bind.execute(
        sa.text("SELECT id, notification_providers FROM users")
    ).fetchall()
    for user_id, raw_providers in rows:
        if str(user_id) not in native_user_ids:
            continue
        providers = _parse_providers(raw_providers)
        if "web_push" not in providers or "mobile_app" in providers:
            continue
        updated = [name for name in _ORDER if name in {*providers, "mobile_app"}]
        bind.execute(
            sa.text(
                "UPDATE users SET notification_providers = :providers WHERE id = :id"
            ),
            {"providers": json.dumps(updated), "id": user_id},
        )


def downgrade() -> None:
    """Collapse ``mobile_app`` back into ``web_push`` in ``users.notification_providers``."""
    bind = op.get_bind()
    rows = bind.execute(
        sa.text("SELECT id, notification_providers FROM users")
    ).fetchall()
    for user_id, raw_providers in rows:
        providers = _parse_providers(raw_providers)
        if "mobile_app" not in providers:
            continue
        selected = {p for p in providers if p != "mobile_app"} | {"web_push"}
        updated = [
            name for name in ("web_push", "ntfy", "pushover") if name in selected
        ]
        bind.execute(
            sa.text(
                "UPDATE users SET notification_providers = :providers WHERE id = :id"
            ),
            {"providers": json.dumps(updated), "id": user_id},
        )
