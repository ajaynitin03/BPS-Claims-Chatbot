"""Database engine/session management. SQLite by default, PostgreSQL via DATABASE_URL."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


_engine: Engine | None = None
_SessionLocal: sessionmaker | None = None


def configure_engine(url: str | None = None) -> Engine:
    global _engine, _SessionLocal
    url = url or get_settings().sqlalchemy_url
    kwargs = {"future": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False, "timeout": 30}
    _engine = create_engine(url, **kwargs)
    if url.startswith("sqlite"):
        @event.listens_for(_engine, "connect")
        def _sqlite_pragmas(dbapi_conn, _):  # noqa: ANN001
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.execute("PRAGMA journal_mode=WAL")
            cur.close()
    _SessionLocal = sessionmaker(bind=_engine, expire_on_commit=False, autoflush=False)
    return _engine


def get_engine() -> Engine:
    if _engine is None:
        configure_engine()
    return _engine  # type: ignore[return-value]


def SessionLocal() -> Session:  # noqa: N802
    if _SessionLocal is None:
        configure_engine()
    return _SessionLocal()  # type: ignore[misc]


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _alembic_config():  # noqa: ANN202
    from pathlib import Path

    from alembic.config import Config

    backend = Path(__file__).resolve().parents[2]
    cfg = Config()
    cfg.set_main_option("script_location", str(backend / "migrations"))
    return cfg


class SchemaOutOfDate(RuntimeError):
    pass


def create_all() -> None:
    """Bring the schema to the latest Alembic revision."""
    from alembic import command

    from app import models  # noqa: F401  (register models)
    engine = get_engine()
    tables = set(inspect(engine).get_table_names())
    if tables and "alembic_version" not in tables:
        raise SchemaOutOfDate("This database was created by an earlier version. "
                              "Run start.ps1 -Reset to rebuild the demo database.")
    with engine.begin() as connection:
        cfg = _alembic_config()
        cfg.attributes["connection"] = connection
        command.upgrade(cfg, "head")


def drop_all() -> None:
    from app import models  # noqa: F401
    engine = get_engine()
    Base.metadata.drop_all(engine)
    with engine.begin() as connection:
        connection.execute(text("DROP TABLE IF EXISTS alembic_version"))
