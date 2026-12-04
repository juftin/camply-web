"""
Tests for backend.provision CLI script.
"""

import uuid

import pytest
from sqlalchemy import select

from camply.db.models import User
from camply.server.provision import provision_admin
from tests.server.conftest import maker


class TestProvisionAdmin:
    """Test provisioning administrator by UUID."""

    @pytest.mark.asyncio
    async def test_provision_admin_success(self) -> None:
        user_id = uuid.uuid4()
        async with maker() as session:
            user = User(
                id=user_id,
                email=f"provision_{user_id.hex[:6]}@example.com",
                is_admin=False,
            )
            session.add(user)
            await session.commit()

        # Run provision
        async with maker() as session:
            await provision_admin(str(user_id), session=session)

        async with maker() as session:
            result = await session.execute(select(User).where(User.id == user_id))
            updated_user = result.scalar_one()
            assert updated_user.is_admin is True

    @pytest.mark.asyncio
    async def test_provision_admin_invalid_uuid(self) -> None:
        with pytest.raises(SystemExit):
            async with maker() as session:
                await provision_admin("not-a-uuid", session=session)

    @pytest.mark.asyncio
    async def test_provision_admin_nonexistent_user(self) -> None:
        with pytest.raises(SystemExit):
            async with maker() as session:
                await provision_admin(str(uuid.uuid4()), session=session)

    def test_provision_cli_main_validates_args_and_runs_default_session(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """CLI main exits with usage when UUID arg is missing and uses default DB session when provided."""
        import asyncio
        import sys
        from unittest.mock import patch

        from camply.server import provision as provision_mod

        monkeypatch.setattr(sys, "argv", ["camply.server.provision"])
        with pytest.raises(SystemExit) as exc_info:
            provision_mod.main()
        assert exc_info.value.code == 1
        assert "Usage:" in capsys.readouterr().err

        user_id = uuid.uuid4()

        async def seed() -> None:
            async with maker() as session:
                session.add(
                    User(
                        id=user_id,
                        email=f"cli_provision_{user_id.hex[:6]}@example.com",
                        is_admin=False,
                    )
                )
                await session.commit()

        asyncio.run(seed())

        monkeypatch.setattr(sys, "argv", ["camply.server.provision", str(user_id)])
        with patch.object(type(provision_mod.db), "get_session", side_effect=maker):
            provision_mod.main()

        async def verify() -> bool:
            async with maker() as session:
                user = await session.get(User, user_id)
                return bool(user and user.is_admin)

        assert asyncio.run(verify()) is True
