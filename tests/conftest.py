import os
import sys

TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://chat:chat@127.0.0.1:5433/chat_storage_test",
)
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
TEST_API_KEY = "pytest-api-key-not-for-production-use!!"
os.environ.setdefault("API_KEY", TEST_API_KEY)

if "app.core.config" in sys.modules:
    from app.core.config import get_settings

    get_settings.cache_clear()

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from pytest_asyncio import is_async_test
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

import app.domain.chat.models.message  # noqa: F401
import app.domain.chat.models.session  # noqa: F401
from app.db.base import DBBaseModel
from app.db.session import get_db


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    loop = pytest.mark.asyncio(loop_scope="session")
    for item in items:
        if is_async_test(item):
            item.add_marker(loop, append=False)


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def test_engine():
    engine = create_async_engine(TEST_DATABASE_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(DBBaseModel.metadata.drop_all)
        await conn.run_sync(DBBaseModel.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(DBBaseModel.metadata.drop_all)
    await engine.dispose()


@pytest_asyncio.fixture(scope="function", loop_scope="session")
async def db_session(test_engine) -> AsyncSession:
    conn = await test_engine.connect()
    trans = await conn.begin()
    session = AsyncSession(
        bind=conn,
        join_transaction_mode="create_savepoint",
        expire_on_commit=False,
    )
    yield session
    await session.close()
    await trans.rollback()
    await conn.close()


@pytest.fixture
def test_user() -> str:
    return "test-user-alpha"


@pytest.fixture
def other_user() -> str:
    return "test-user-beta"


@pytest_asyncio.fixture(scope="function", loop_scope="session")
async def client(db_session: AsyncSession) -> AsyncClient:
    from app.main import app

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        ac.headers["X-API-Key"] = TEST_API_KEY
        yield ac

    app.dependency_overrides.clear()
