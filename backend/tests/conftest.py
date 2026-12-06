from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.config import Settings
from app.db.database import build_engine, get_db
from app.db.models import Base
from app.db.seed import seed_demo_data
from app.main import app


@pytest.fixture(scope="session")
def test_settings():
    return Settings(_env_file=None, app_env="test", demo_mode=True, jwt_secret_key="phase02-tests-signing-secret-0123456789",
                    demo_user_password="TestDemoPassword!", ai_provider="mock", ai_fallback_providers="mock",
                    login_rate_limit_source_failures=1000, login_rate_limit_account_failures=1000)


@pytest.fixture(scope="session")
def db_factory(tmp_path_factory, test_settings):
    path = tmp_path_factory.mktemp("infinity-phase02") / "test.sqlite3"
    engine = build_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)
    db = factory()
    seed_demo_data(db, test_settings)
    db.close()
    yield factory
    engine.dispose()


@pytest.fixture
def db(db_factory):
    session = db_factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client(db_factory, test_settings):
    def override_db():
        session = db_factory()
        try:
            yield session
        finally:
            session.close()

    from app.config import get_settings
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_settings] = lambda: test_settings
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
