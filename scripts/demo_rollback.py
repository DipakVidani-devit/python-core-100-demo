"""Demo: a real PostgreSQL transaction rollback.

Usage: python scripts/demo_rollback.py   (needs DATABASE_URL in .env)

The API checks categories before inserting, so a bad bulk request never reaches
the database. This script calls the repository directly to show what the
transaction does: item 0 ("Pen") is inserted, item 1 fails with a foreign key
error, and PostgreSQL undoes item 0 too. The product count does not change.
"""

import os
import sys
from decimal import Decimal

# Make `import core` work when this file is run as a script from any folder.
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app.config import load_settings  # noqa: E402
from app.db import create_pool  # noqa: E402
from app.repositories.pg_product_repository import PgProductRepository  # noqa: E402
from core import ValidationError, load_env_file  # noqa: E402


def count_products(repo):
    items, total = repo.find_all({}, "created_at", "asc", 1, 0)
    return total


def main():
    load_env_file(os.path.join(ROOT, ".env"))
    pool = create_pool(load_settings())
    repo = PgProductRepository(pool)
    items = [
        {
            "name": "Pen",
            "description": None,
            "price": Decimal("1.50"),
            "stock": 5,
            "category_id": None,
        },
        {
            "name": "Ghost",
            "description": None,
            "price": Decimal("1.00"),
            "stock": 1,
            "category_id": 999999,
        },
    ]
    try:
        print("Products before:", count_products(repo))
        try:
            repo.create_many(items)
        except ValidationError as error:
            print("Insert failed:", error.details)
        print("Products after: ", count_products(repo), "(Pen was rolled back)")
    finally:
        pool.close()


if __name__ == "__main__":
    main()
