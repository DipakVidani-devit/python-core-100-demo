"""Create the database tables.  Usage: python scripts/init_db.py [--seed]

WARNING: db/schema.sql DROPS and recreates the tables, so all existing data is lost.
Only run it on a development database. (psql is not needed, psycopg runs the SQL.)
"""

import argparse
import os
import sys

# Make `import core` work when this file is run as a script from any folder.
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import psycopg  # noqa: E402

from app.db import DatabaseConnectionError, check_connection  # noqa: E402
from core.config import get_env, load_env_file  # noqa: E402


def _read_sql(name):
    with open(os.path.join(ROOT, "db", name), encoding="utf-8") as sql_file:
        return sql_file.read()


def init_database(database_url, seed=False):
    """Run schema.sql (and seed.sql if seed=True) in one transaction."""
    with psycopg.connect(
        database_url
    ) as conn:  # commits on success, rolls back on error
        conn.execute(_read_sql("schema.sql"))
        if seed:
            conn.execute(_read_sql("seed.sql"))


def main():
    parser = argparse.ArgumentParser(description="Create tables (drops existing ones).")
    parser.add_argument("--seed", action="store_true", help="also insert sample data")
    args = parser.parse_args()

    load_env_file(os.path.join(ROOT, ".env"))
    database_url = get_env("DATABASE_URL")
    if not database_url:
        print("DATABASE_URL is not set. Put it in .env or the environment.")
        sys.exit(1)
    try:
        check_connection(database_url)
    except DatabaseConnectionError as error:
        print(error)
        sys.exit(1)
    init_database(database_url, args.seed)
    print("Database ready" + (" (with sample data)." if args.seed else "."))


if __name__ == "__main__":
    main()
