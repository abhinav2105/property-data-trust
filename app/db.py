"""Database connection."""

import os
from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row


class DatabaseNotConfigured(RuntimeError):
    pass


@contextmanager
def connect() -> Iterator[psycopg.Connection]:
    """Open a connection for one unit of work.

    Commits if the block finishes and rolls back if it raises, so related
    changes are saved together or not at all.
    """
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise DatabaseNotConfigured("DATABASE_URL is not set")
    # prepare_threshold=None: Neon's pooled address can hand each transaction a
    # different server connection, so we avoid prepared statements.
    with psycopg.connect(
        url, row_factory=dict_row, prepare_threshold=None, connect_timeout=10
    ) as conn:
        yield conn
