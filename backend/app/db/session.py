"""SQLite engine and session helpers."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import Base
from app.paths import db_path

_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None


def _configure_sqlite(engine: Engine) -> None:
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, connection_record) -> None:  # type: ignore[no-untyped-def]
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()


def get_engine(path: Path | None = None) -> Engine:
    global _engine, _SessionLocal
    target = path or db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    url = f"sqlite:///{target.as_posix()}"
    if _engine is None or str(_engine.url) != url:
        _engine = create_engine(url, future=True)
        _configure_sqlite(_engine)
        _SessionLocal = sessionmaker(bind=_engine, autoflush=False, autocommit=False, future=True)
    return _engine


def get_session_factory(path: Path | None = None) -> sessionmaker[Session]:
    get_engine(path)
    assert _SessionLocal is not None
    return _SessionLocal


@contextmanager
def session_scope(path: Path | None = None) -> Iterator[Session]:
    factory = get_session_factory(path)
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def init_db(path: Path | None = None) -> Path:
    """Create all tables (Milestone 1 bootstrap). Alembic used for later migrations."""
    engine = get_engine(path)
    Base.metadata.create_all(bind=engine)
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
        conn.commit()
    return path or db_path()


def reset_engine() -> None:
    """Test helper to clear cached engine."""
    global _engine, _SessionLocal
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _SessionLocal = None
