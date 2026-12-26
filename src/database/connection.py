import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

ENV_PATH = Path(__file__).resolve().parent.parent.parent / ".env"
load_dotenv(dotenv_path=ENV_PATH)


class DatabaseConfigError(RuntimeError):
    """Raised when DATABASE_URL is missing or invalid."""


class DatabaseConnectionError(RuntimeError):
    """Raised when a PostgreSQL/database operation fails due to connectivity."""


def normalize_database_url(database_url: str | None = None) -> str:
    raw = (
        database_url
        if database_url is not None
        else os.getenv("DATABASE_URL", "")
    ).strip()

    if not raw:
        raise DatabaseConfigError(
            "DATABASE_URL is not configured. Set DATABASE_URL in .env or Render Environment."
        )

    if raw.startswith("postgres://"):
        return "postgresql+psycopg://" + raw[len("postgres://") :]

    if raw.startswith("postgresql://"):
        return "postgresql+psycopg://" + raw[len("postgresql://") :]

    return raw


def create_db_engine(database_url: str | None = None, echo: bool = False) -> Engine:
    url = normalize_database_url(database_url)
    kwargs: dict = {"echo": echo, "future": True}
    if not url.startswith("sqlite"):
        kwargs["pool_pre_ping"] = True
        kwargs["pool_recycle"] = 300
    return create_engine(url, **kwargs)


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@contextmanager
def session_scope(
    session_factory: sessionmaker[Session],
) -> Iterator[Session]:
    session = session_factory()
    try:
        yield session
        session.commit()
    except SQLAlchemyError as exc:
        session.rollback()
        raise DatabaseConnectionError(f"Database transaction failed: {exc}") from exc
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def init_db(engine: Engine | None = None) -> Engine:
    from src.database.models import Base

    target_engine = engine or create_db_engine()
    try:
        Base.metadata.create_all(bind=target_engine)
    except SQLAlchemyError as exc:
        raise DatabaseConnectionError(f"Failed to initialize database schema: {exc}") from exc
    return target_engine


def check_connection(engine: Engine) -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError as exc:
        raise DatabaseConnectionError(f"Database health check failed: {exc}") from exc
