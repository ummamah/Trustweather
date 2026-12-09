"""Engine and session factory.

Both the api container and the collectors container import this. They are
separate processes with separate pools; the database is the only thing they
share, which is what lets the dashboard restart without stopping collection.
"""

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings

settings = get_settings()

_session_factory: sessionmaker[Session] | None = None


def SessionLocal() -> Session:
    """Create the database engine only when a DB-backed endpoint is requested."""
    global _session_factory
    if _session_factory is None:
        engine = create_engine(
            settings.database_url,
            # Collectors hold connections open for hours between polls; without
            # this a stale socket surfaces as a random OperationalError.
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=10,
            future=True,
        )
        _session_factory = sessionmaker(
            bind=engine,
            autoflush=False,
            expire_on_commit=False,
        )
    return _session_factory()


def get_db() -> Iterator[Session | None]:
    """FastAPI dependency: one session per request, always closed."""
    try:
        db = SessionLocal()
    except ImportError:
        # Database-independent prototype routes can still run when the optional
        # PostgreSQL driver cannot load. Readiness reports this as degraded.
        yield None
        return
    try:
        yield db
    finally:
        db.close()
