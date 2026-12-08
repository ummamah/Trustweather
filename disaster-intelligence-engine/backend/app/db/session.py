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

engine = create_engine(
    settings.database_url,
    # Collectors hold connections open for hours between polls; without this a
    # stale socket surfaces as a random OperationalError on the next fetch.
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
    future=True,
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """FastAPI dependency: one session per request, always closed."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
