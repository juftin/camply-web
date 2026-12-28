"""
Database Connections
"""

from enum import Enum
from pathlib import Path
from typing import Any, AsyncGenerator, ClassVar, Optional

import platformdirs
import sqlalchemy.engine
from pydantic import Field, PrivateAttr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool


class DatabaseDrivers(str, Enum):
    """
    Database drivers
    """

    POSTGRES = "postgresql+psycopg"
    SQLITE = "sqlite+aiosqlite"


DEFAULT_SQLITE_FILE = Path(platformdirs.user_data_dir(appname="camply")) / "camply.db"


class DatabaseConfig(BaseSettings):
    """
    Database Configuration
    """

    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
        env_prefix="CAMPLY_DB_",
        case_sensitive=False,
    )

    DRIVERNAME: DatabaseDrivers = DatabaseDrivers.SQLITE
    USERNAME: str = "camply"
    PASSWORD: Optional[str] = None
    HOST: str = f"/{DEFAULT_SQLITE_FILE}"
    PORT: Optional[int] = None
    DATABASE: str = "camply"
    STATEMENT_TIMEOUT_MS: int = Field(default=10000, ge=0)
    POOL_SIZE: int = Field(default=5, ge=1)
    MAX_OVERFLOW: int = Field(default=10, ge=0)
    POOL_TIMEOUT: int = Field(default=30, ge=1)
    _engine: Optional[AsyncEngine] = PrivateAttr(default=None)
    _maker: Optional[async_sessionmaker[AsyncSession]] = PrivateAttr(default=None)

    @property
    def url(self) -> sqlalchemy.engine.URL:
        """
        Get the database URL
        """
        if self.DRIVERNAME == DatabaseDrivers.SQLITE:
            filename = self.HOST.replace("//", "/")
            return sqlalchemy.engine.URL.create(
                drivername=self.DRIVERNAME.value,
                database=filename
                if filename == ":memory:"
                else str(Path(filename).expanduser().resolve()),
            )
        return sqlalchemy.engine.URL.create(
            drivername=str(self.DRIVERNAME.value),
            username=(
                self.USERNAME if self.DRIVERNAME != DatabaseDrivers.SQLITE else None
            ),
            password=(
                self.PASSWORD if self.DRIVERNAME != DatabaseDrivers.SQLITE else None
            ),
            host=self.HOST,
            port=(self.PORT if self.DRIVERNAME != DatabaseDrivers.SQLITE else None),
            database=(
                self.DATABASE if self.DRIVERNAME != DatabaseDrivers.SQLITE else None
            ),
        )

    def create_async_engine(
        self, *, statement_timeout_ms: int | None = None, **kwargs: Any
    ) -> AsyncEngine:
        """
        Get the SQLAlchemy engine
        """
        if self.DRIVERNAME == DatabaseDrivers.SQLITE and self.HOST != ":memory:":
            sqlite_file = Path(str(self.url.database))
            sqlite_file.parent.mkdir(parents=True, exist_ok=True)
        try:
            engine_kwargs = dict(kwargs)
            if self.DRIVERNAME == DatabaseDrivers.POSTGRES:
                timeout_ms = (
                    self.STATEMENT_TIMEOUT_MS
                    if statement_timeout_ms is None
                    else statement_timeout_ms
                )
                if timeout_ms > 0:
                    connect_args = dict(engine_kwargs.get("connect_args") or {})
                    existing_opts = str(connect_args.get("options") or "").strip()
                    timeout_opt = f"-c statement_timeout={timeout_ms}"
                    if "statement_timeout=" not in existing_opts:
                        connect_args["options"] = (
                            f"{existing_opts} {timeout_opt}".strip()
                        )
                    engine_kwargs["connect_args"] = connect_args
                if engine_kwargs.get("poolclass") is not NullPool:
                    engine_kwargs.setdefault("pool_pre_ping", True)
                    engine_kwargs.setdefault("pool_size", self.POOL_SIZE)
                    engine_kwargs.setdefault("max_overflow", self.MAX_OVERFLOW)
                    engine_kwargs.setdefault("pool_timeout", self.POOL_TIMEOUT)
            engine = create_async_engine(
                str(self.url)
                if self.DRIVERNAME == DatabaseDrivers.SQLITE
                else self.url,
                **engine_kwargs,
            )
        except ModuleNotFoundError as exc:
            if self.DRIVERNAME != DatabaseDrivers.POSTGRES or exc.name != "psycopg":
                raise
            raise RuntimeError(
                "PostgreSQL support requires installing 'camply-web[postgres]'."
            ) from exc

        if self.DRIVERNAME == DatabaseDrivers.SQLITE:
            from sqlalchemy import event

            @event.listens_for(engine.sync_engine, "connect")
            def configure_connection(connection: Any, record: Any) -> None:
                """Enforce references and bound local write contention on every connection."""
                cursor = connection.cursor()
                cursor.execute("PRAGMA busy_timeout=1000")
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.execute("PRAGMA journal_mode=WAL")
                cursor.close()

        return engine

    def open(self) -> None:
        """Reuse engine resources within the standalone application's event loop."""
        if self._engine is None:
            self._engine = self.create_async_engine()
            self._maker = async_sessionmaker(
                self._engine, expire_on_commit=False, autoflush=False
            )

    async def close(self) -> None:
        """Dispose lifespan-owned resources before the event loop closes."""
        if self._engine is not None:
            await self._engine.dispose()
        self._engine = None
        self._maker = None

    def get_session_maker(self, **kwargs: Any) -> async_sessionmaker[AsyncSession]:
        """
        Get an async session maker for the database
        """
        if self._maker is not None and not kwargs:
            return self._maker
        engine_kwargs = dict(kwargs)
        if (
            self._maker is None
            and self.DRIVERNAME == DatabaseDrivers.POSTGRES
            and "poolclass" not in engine_kwargs
        ):
            # Avoid leaking idle QueuePool connections when no lifespan owns db.open().
            engine_kwargs["poolclass"] = NullPool
        return async_sessionmaker(
            self.create_async_engine(**engine_kwargs),
            class_=AsyncSession,
            autocommit=False,
            expire_on_commit=False,
            autoflush=False,
        )

    def get_session(self, **kwargs: Any) -> AsyncSession:
        """
        Get an async session for the database
        """
        async_session_maker = self.get_session_maker(**kwargs)
        return async_session_maker()

    async def yield_session(self) -> AsyncGenerator[AsyncSession, None]:
        """
        Yield an async session for the database
        """
        async with self.get_session() as session:
            yield session


db = DatabaseConfig()
