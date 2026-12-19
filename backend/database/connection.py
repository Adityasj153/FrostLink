"""Database engine, session management, and health checks for FrostLink."""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
from typing import Any

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.config.logging_config import get_logger
from backend.config.settings import Settings, get_settings
from backend.database.models import Base

logger = get_logger("database.connection")

_ENGINE: Engine | None = None
_SESSION_FACTORY: sessionmaker[Session] | None = None


def create_db_engine(settings: Settings | None = None, database_url: str | None = None) -> Engine:
    """Create a configured SQLAlchemy Engine for PostgreSQL (psycopg 3) or SQLite."""
    cfg = settings or get_settings()
    url = database_url or cfg.database_url

    if url.startswith("sqlite"):
        kwargs: dict[str, Any] = {
            "connect_args": {"check_same_thread": False},
            "echo": cfg.db_echo,
            "future": True,
        }
        if ":memory:" in url:
            kwargs["poolclass"] = StaticPool
        engine = create_engine(url, **kwargs)

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection: Any, _connection_record: Any) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        return engine

    return create_engine(
        url,
        pool_size=cfg.db_pool_size,
        max_overflow=cfg.db_max_overflow,
        pool_pre_ping=True,
        pool_recycle=1800,
        echo=cfg.db_echo,
        future=True,
    )


def get_engine() -> Engine:
    """Return the singleton database engine."""
    global _ENGINE
    if _ENGINE is None:
        _ENGINE = create_db_engine()
    return _ENGINE


def get_session_factory() -> sessionmaker[Session]:
    """Return the singleton SQLAlchemy session factory."""
    global _SESSION_FACTORY
    if _SESSION_FACTORY is None:
        _SESSION_FACTORY = sessionmaker(
            bind=get_engine(),
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )
    return _SESSION_FACTORY


def reset_engine(new_engine: Engine | None = None) -> None:
    """Dispose the existing engine and optionally swap in a new one (useful for tests)."""
    global _ENGINE, _SESSION_FACTORY
    if _ENGINE is not None:
        _ENGINE.dispose()
    _ENGINE = new_engine
    _SESSION_FACTORY = (
        sessionmaker(bind=new_engine, autoflush=False, autocommit=False, expire_on_commit=False)
        if new_engine is not None
        else None
    )


def get_session() -> Session:
    """Create and return a new SQLAlchemy Session."""
    return get_session_factory()()


@contextmanager
def session_scope(session: Session | None = None) -> Generator[Session, None, None]:
    """Provide a transactional scope around a series of database operations.

    If an existing ``session`` is passed, it is reused without committing/closing
    so callers can compose multi-step transactions safely.
    """
    if session is not None:
        yield session
        return

    db = get_session()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def init_db(engine: Engine | None = None) -> None:
    """Create all database tables defined in ORM metadata."""
    target = engine or get_engine()
    Base.metadata.create_all(bind=target)
    logger.info("Database schema initialized", extra={"event": "db.init", "dialect": target.dialect.name})


def check_db_health(engine: Engine | None = None) -> dict[str, Any]:
    """Verify database connectivity with a lightweight ping query."""
    target = engine or get_engine()
    try:
        with target.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "healthy", "dialect": target.dialect.name}
    except Exception as exc:
        logger.error("Database health check failed", extra={"event": "db.health_error", "error": str(exc)})
        return {"status": "unhealthy", "dialect": target.dialect.name, "error": str(exc)}
