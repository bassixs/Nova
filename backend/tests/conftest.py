"""Pytest fixtures with ephemeral PostgreSQL 16, Alembic migrations, and strict mock mode."""

import os
import shutil
import tempfile
from collections.abc import AsyncIterator, Callable, Iterator
from pathlib import Path
from urllib.parse import urlparse, urlunparse

import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.core.config import Settings, get_settings
from app.main import create_app
from app.services.seed import seed_database

BACKEND_ROOT = Path(__file__).resolve().parent.parent


def _normalize_asyncpg_url(raw_url: str) -> str:
    parsed = urlparse(raw_url)
    scheme = "postgresql+asyncpg"
    netloc = parsed.netloc
    if parsed.password == "":
        host = parsed.hostname or "127.0.0.1"
        host_port = f"{host}:{parsed.port}" if parsed.port else host
        netloc = f"{parsed.username}@{host_port}" if parsed.username else host_port
    return urlunparse(parsed._replace(scheme=scheme, netloc=netloc))


@pytest.fixture(autouse=True)
def _force_mock_mode_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Guarantee all tests execute strictly in AI_PROVIDER_MODE=mock."""
    monkeypatch.setenv("AI_PROVIDER_MODE", "mock")
    monkeypatch.setenv("REGISTRATION_MODE", "invite_only")
    monkeypatch.setenv("ALPHA_INVITE_CODE", "NOVA-ALPHA-2026")
    monkeypatch.setenv("COOKIE_SECURE", "false")
    monkeypatch.setenv("AITUNNEL_API_KEY", "")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture(scope="session")
def postgres_url() -> Iterator[str]:
    """Provide a real PostgreSQL 16 database URL (TEST_DATABASE_URL or ephemeral pgserver)."""
    env_url = os.environ.get("TEST_DATABASE_URL")
    if env_url:
        yield _normalize_asyncpg_url(env_url)
        return

    import pgserver

    pg_dir = tempfile.mkdtemp(prefix="novalab_pg_")
    server = pgserver.get_server(pg_dir)
    try:
        async_url = _normalize_asyncpg_url(server.get_uri())
        cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
        cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
        cfg.attributes["database_url"] = async_url
        command.upgrade(cfg, "head")
        yield async_url
    finally:
        server.cleanup()
        shutil.rmtree(pg_dir, ignore_errors=True)


@pytest.fixture
def test_settings(postgres_url: str) -> Settings:
    """Return isolated Settings bound to the test PostgreSQL instance and mock AI mode."""
    settings = Settings(
        database_url=postgres_url,
        ai_provider_mode="mock",
        aitunnel_api_key="",
        registration_mode="invite_only",
        alpha_invite_code="NOVA-ALPHA-2026",
        session_secret="test-session-secret-0123456789abcdef",
        cookie_secure=False,
        seed_admin_login="admin",
        seed_admin_password="AdminPassword123!",
    )
    assert settings.ai_provider_mode == "mock"
    return settings


@pytest.fixture
async def db_engine(test_settings: Settings) -> AsyncIterator[AsyncEngine]:
    """Create a per-test async engine with NullPool and clean/seed DB state."""
    engine = create_async_engine(test_settings.database_url, poolclass=NullPool)
    session_factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    async with session_factory() as session:
        await session.execute(
            text(
                "TRUNCATE TABLE "
                "usage_ledger, images, messages, chats, models, invites, "
                "workspace_members, workspaces, user_sessions, users, system_limits "
                "RESTART IDENTITY CASCADE"
            )
        )
        await session.commit()
        await seed_database(session, test_settings)

    try:
        yield engine
    finally:
        await engine.dispose()


@pytest.fixture
def session_factory(db_engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Return session_factory bound to the current test's AsyncEngine."""
    return async_sessionmaker(
        bind=db_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )


@pytest.fixture
async def db_session(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    """Yield an AsyncSession for direct service/DB assertions."""
    async with session_factory() as session:
        yield session


@pytest.fixture
def app(
    test_settings: Settings,
    db_engine: AsyncEngine,
    session_factory: async_sessionmaker[AsyncSession],
):
    """Create FastAPI app wired to the per-test PostgreSQL engine."""
    application = create_app(test_settings)
    application.state.engine = db_engine
    application.state.session_factory = session_factory
    return application


@pytest.fixture
def make_client(app) -> Callable[[], AsyncClient]:
    """Factory creating independent AsyncClient instances with isolated cookie jars."""

    def _factory() -> AsyncClient:
        return AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        )

    return _factory


@pytest.fixture
async def client(make_client: Callable[[], AsyncClient]) -> AsyncIterator[AsyncClient]:
    """Default HTTP test client."""
    async with make_client() as ac:
        yield ac
