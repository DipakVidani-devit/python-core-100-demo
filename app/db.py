"""PostgreSQL connection pool.

A pool keeps a few open connections and lends them out, because opening a new
connection per request is slow (like pg.Pool in node-postgres).

How to use it in a repository:

    with pool.connection() as conn:
        conn.execute("SELECT ...", (value,))

Leaving the `with` block normally COMMITS the transaction. If an exception
is raised inside the block it ROLLBACKS, and the connection goes back to the pool.
That is why "bulk create" is all-or-nothing: all inserts live in one `with` block.
"""

import time

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool


class DatabaseConnectionError(Exception):
    """DATABASE_URL is wrong or the server is not reachable."""


def check_connection(database_url):
    """Open one connection and close it, so a bad DATABASE_URL fails fast with the real reason.

    Without this, the pool keeps retrying in the background and only says
    "pool initialization incomplete" after its timeout, hiding why it failed.
    """
    try:
        psycopg.connect(database_url, connect_timeout=5).close()
    except psycopg.Error as error:
        # First line only: psycopg repeats the same reason for every address it tried.
        # The URL itself is not put in the message because it contains the password.
        reason = str(error).strip().splitlines()[0]
        raise DatabaseConnectionError(
            "Cannot connect to PostgreSQL: %s\n"
            "Check DATABASE_URL in .env, format: postgresql://USER:PASSWORD@HOST:PORT/DBNAME"
            % reason
        ) from None


def create_pool(settings):
    check_connection(settings.database_url)
    pool = ConnectionPool(
        settings.database_url,
        min_size=settings.pool_min,
        max_size=settings.pool_max,
        kwargs={"row_factory": dict_row},  # rows come back as dicts, not tuples
        open=True,
    )
    try:
        pool.wait(timeout=10)  # fail fast if the database is unreachable
    except Exception:
        pool.close()
        raise
    return pool


def check_db(pool):
    """Run SELECT 1 and return how long it took in ms. Raises if the DB is down."""
    start = time.perf_counter()
    with pool.connection(timeout=3) as conn:
        conn.execute("SELECT 1")
    return round((time.perf_counter() - start) * 1000, 1)
