"""Database fixture. Tests that need it are skipped without TEST_DATABASE_URL."""

import os
from urllib.parse import urlsplit

import psycopg
import pytest

from scripts.migrate import migrate


@pytest.fixture
def db(monkeypatch):
    """An empty, migrated database. Everything already in it is wiped."""
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set")
    # This fixture deletes everything, so it only accepts a database named for tests.
    if "test" not in urlsplit(url).path:
        pytest.fail("TEST_DATABASE_URL must point to a database with 'test' in its name")
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("DROP SCHEMA public CASCADE")
        conn.execute("CREATE SCHEMA public")
    migrate(url)
    monkeypatch.setenv("DATABASE_URL", url)
    with psycopg.connect(url, autocommit=True) as conn:
        yield conn
