"""Test isolation: a fresh SQLite database and object store for each test."""
import os
import tempfile
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient

# Override before application import; never use the developer's database.
_boot = tempfile.TemporaryDirectory(prefix='vcs-test-bootstrap-')
os.environ['VCS_DATA'] = _boot.name
os.environ['DATABASE_URL'] = 'sqlite:///' + (Path(_boot.name) / 'bootstrap.db').as_posix()
import Rest  # noqa: E402
import storage  # noqa: E402


@pytest.fixture
def client(tmp_path, monkeypatch):
    engine = create_engine('sqlite:///' + (tmp_path / 'metadata.db').as_posix(),
                           connect_args={'check_same_thread': False})
    monkeypatch.setattr(Rest, 'engine', engine)
    monkeypatch.setattr(Rest, 'Session', sessionmaker(bind=engine, expire_on_commit=False))
    monkeypatch.setattr(storage, 'DATA', tmp_path)
    try:
        with TestClient(Rest.app) as c:
            yield c
    finally:
        engine.dispose()
