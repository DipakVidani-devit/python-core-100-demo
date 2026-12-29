"""API tests against a real PostgreSQL. Skipped when no database is reachable.

WARNING: setUp runs db/schema.sql which DROPS the tables. Use a test database
(TEST_DATABASE_URL), not one holding data you care about.
"""
import os
import unittest

import psycopg

from app.config import Settings
from app.db import create_pool
from app.main import create_app
from app.repositories.pg_product_repository import PgProductRepository
from core.config import load_env_file
from core.errors import ValidationError
from scripts.init_db import ROOT, init_database
from tests.api_cases import ApiCases
from tests.helpers import RunningServer

load_env_file(os.path.join(ROOT, ".env"))
DATABASE_URL = os.environ.get("TEST_DATABASE_URL") or os.environ.get("DATABASE_URL")


def database_is_reachable():
    if not DATABASE_URL:
        return False
    try:
        psycopg.connect(DATABASE_URL, connect_timeout=3).close()
        return True
    except psycopg.Error:
        return False


@unittest.skipUnless(database_is_reachable(), "PostgreSQL not configured or not reachable")
class PostgresApiTests(ApiCases, unittest.TestCase):
    def setUp(self):
        init_database(DATABASE_URL, seed=False)  # fresh empty tables for every test
        self.settings = Settings(storage="postgres", database_url=DATABASE_URL, pool_min=1, pool_max=4)
        app, self.cleanup = create_app(self.settings)
        self.running = RunningServer(app)
        self.client = self.running.client

    def tearDown(self):
        self.running.stop()
        self.cleanup()

    def test_health_shows_postgres(self):
        status, _, body = self.client.get("/health")
        self.assertEqual(status, 200)
        self.assertEqual(body["storage"], "postgres")
        self.assertTrue(body["database"]["ok"])
        self.assertIn("latency_ms", body["database"])

    def test_repository_bulk_rolls_back_on_database_error(self):
        # The service checks categories first, so call the repository directly
        # to prove the DATABASE itself rolls back when item 3 fails.
        pool = create_pool(self.settings)
        try:
            repo = PgProductRepository(pool)
            items = []
            for name in ("A", "B", "C"):
                category_id = 999 if name == "C" else None
                items.append({"name": name, "description": None, "price": 1, "stock": 1,
                              "category_id": category_id})
            with self.assertRaises(ValidationError):
                repo.create_many(items)
            products, total = repo.find_all({}, "name", "asc", 10, 0)
            self.assertEqual(total, 0)
        finally:
            pool.close()

    def test_reports(self):
        books = self.make_category("Books")
        self.make_category("Empty")
        self.make_product(name="Cheap", price="10.00", stock=2, category_id=books["id"])
        self.make_product(name="Pricey", price="30.00", stock=1, category_id=books["id"])
        self.make_product(name="Plenty", price="20.00", stock=50)

        status, _, body = self.client.get("/reports/inventory-by-category")
        self.assertEqual(status, 200)
        rows = {}
        for row in body["data"]:
            rows[row["category_name"]] = row
        self.assertEqual(rows["Books"]["product_count"], 2)
        self.assertEqual(rows["Books"]["total_stock"], 3)
        self.assertEqual(rows["Books"]["inventory_value"], 50.0)  # 10*2 + 30*1
        self.assertEqual(rows["Books"]["avg_price"], 20.0)
        self.assertEqual(rows["Empty"]["product_count"], 0)  # LEFT JOIN keeps it

        status, _, body = self.client.get("/reports/low-stock?threshold=2")
        self.assertEqual(status, 200)
        names = []
        for row in body["data"]:
            names.append(row["name"])
        self.assertEqual(names, ["Pricey", "Cheap"])  # lowest stock first

        status, _, body = self.client.get("/reports/low-stock?threshold=abc")
        self.assertEqual(status, 422)

        status, _, body = self.client.get("/reports/price-summary")
        self.assertEqual(status, 200)
        self.assertEqual(body["product_count"], 3)
        self.assertEqual(body["min_price"], 10.0)
        self.assertEqual(body["max_price"], 30.0)
        self.assertEqual(body["avg_price"], 20.0)

    def test_sql_injection_attempt_is_just_text(self):
        self.make_product(name="Normal", price=1)
        status, _, body = self.client.get("/products?search=" + "%27%3B%20DROP%20TABLE%20products%3B--")
        self.assertEqual(status, 200)
        self.assertEqual(body["pagination"]["total"], 0)
        status, _, body = self.client.get("/products")
        self.assertEqual(body["pagination"]["total"], 1)


if __name__ == "__main__":
    unittest.main()
