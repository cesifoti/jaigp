"""Shared pytest fixtures.

Every test runs against an in-memory SQLite engine. The real dev/prod
PostgreSQL database must never be touched from the test suite.
"""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient

from models.database import Base, get_db


def _import_all_models():
    """Import every model module so all tables register on Base.metadata.

    Mirrors the import list in models/database.py:init_db().
    """
    import models.user  # noqa: F401
    import models.paper  # noqa: F401
    import models.comment  # noqa: F401
    import models.paper_vote  # noqa: F401
    import models.endorsement  # noqa: F401
    import models.review  # noqa: F401
    import models.editorial  # noqa: F401
    import models.stage_history  # noqa: F401
    import models.extension  # noqa: F401
    import models.user_email  # noqa: F401
    import models.notification  # noqa: F401
    import models.message  # noqa: F401
    import models.governance  # noqa: F401


@pytest.fixture
def db_session():
    """Isolated SQLAlchemy session bound to a fresh in-memory SQLite DB.

    StaticPool + check_same_thread=False let the TestClient's worker thread
    share the same in-memory connection as the test thread.
    """
    _import_all_models()
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def client(db_session):
    """FastAPI TestClient whose get_db dependency yields the test's session.

    Not used as a context manager, so app startup/shutdown events
    (init_db, Redis, etc.) never run.
    """
    from main import app

    app.dependency_overrides[get_db] = lambda: db_session
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_db, None)
