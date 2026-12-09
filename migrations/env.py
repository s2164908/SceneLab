"""Alembic needs an explicit connection or DATABASE_URL; tests inject their own connection."""

import os

from alembic import context

from scenelab.storage.database import create_database_engine
from scenelab.storage.models import Base


def migrate(connection):
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


provided = context.config.attributes.get("connection")
if provided is not None:
    migrate(provided)
else:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is required for operator-run migrations")
    engine = create_database_engine(url)
    with engine.connect() as connection:
        migrate(connection)
    engine.dispose()
