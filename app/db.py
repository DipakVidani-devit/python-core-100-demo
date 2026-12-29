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

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool


def create_pool(settings):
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
