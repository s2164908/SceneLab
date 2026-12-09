"""Disposable PostgreSQL infrastructure; production DATABASE_URL is never consulted."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, make_url, text


@pytest.fixture(scope="session")
def test_database_url():
    explicit = os.environ.get("TEST_DATABASE_URL")
    if explicit:
        yield explicit
        return
    import atexit

    import fasteners
    from pgserver import PostgresServer, get_server

    from tests import pg_cluster_reaper as reaper

    # One throw-away cluster per run, under SCENELAB_TEST_PG_BASE (a disk path; default the temp dir, which
    # is a small tmpfs on the worker). A run killed before its finalizer leaves its postmaster behind, so
    # first clear what earlier killed runs left (never a cluster whose run is alive), and make sure this
    # run's exit paths (the finalizer, atexit, SIGTERM) all stop and remove its own.
    base = reaper.base_dir()
    base.mkdir(parents=True, exist_ok=True)
    cleared = [r for r in reaper.reap(base) if r["action"] == "removed"]
    if cleared:
        sys.stderr.write(f"removed {len(cleared)} stale test PostgreSQL cluster(s) under {base}\n")
    root = Path(tempfile.mkdtemp(prefix=reaper.PREFIX, dir=base))
    reaper.write_owner(root)
    cluster = reaper.OwnedCluster(root)
    atexit.register(cluster.final)  # before pgserver registers its own: runs after it
    restore_sigterm = reaper.install_sigterm_cleanup(cluster)
    # pgserver's platform runtime directory is outside the workspace sandbox on macOS.
    PostgresServer.runtime_path = root
    PostgresServer._lock = fasteners.InterProcessLock(root / ".lock")
    try:
        cluster.server = get_server(root / "data", cleanup_mode="stop")
        yield cluster.server.get_uri().replace("postgresql://", "postgresql+psycopg://", 1)
    finally:
        restore_sigterm()
        cluster.release()  # the atexit hook sweeps once more after pgserver's own


@pytest.fixture()
def db_engine(test_database_url):
    from alembic import command
    from alembic.config import Config

    from scenelab.storage.database import create_database_engine

    url = test_database_url.replace("postgresql://", "postgresql+psycopg://", 1)
    admin = create_engine(url)
    schema = "test_scenelab_" + uuid4().hex
    with admin.begin() as conn:
        conn.execute(text(f'CREATE SCHEMA "{schema}"'))
    engine = create_database_engine(url, connect_args={"options": f"-csearch_path={schema}"})
    cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    with engine.begin() as connection:
        cfg.attributes["connection"] = connection
        command.upgrade(cfg, "head")
    # Tests that hand the URL to a fresh engine (the CLI commands) can keep the same search_path.
    # pgserver's Linux URI already carries a query (its socket directory), so merge the option.
    engine.test_database_url = (  # type: ignore[attr-defined]
        make_url(url)
        .update_query_dict({"options": f"-csearch_path={schema}"})
        .render_as_string(hide_password=False)
    )
    try:
        yield engine
    finally:
        engine.dispose()
        with admin.begin() as conn:
            conn.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        admin.dispose()


@pytest.fixture()
def run_repository(db_engine):
    from scenelab.storage.repository import RunRepository

    return RunRepository(db_engine)
