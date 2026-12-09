"""Explicit PostgreSQL engines; application startup never creates/migrates a database."""

from typing import Any

from sqlalchemy import Engine, create_engine
from sqlalchemy.engine import make_url


def create_database_engine(url: str, **kwargs: Any) -> Engine:
    parsed = make_url(url)
    if parsed.get_backend_name() != "postgresql":
        raise ValueError("SceneLab persistence requires PostgreSQL")
    parsed = parsed.set(drivername="postgresql+psycopg")
    return create_engine(parsed, pool_pre_ping=True, **kwargs)
