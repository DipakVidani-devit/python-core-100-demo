"""DB-specific tests against a real PostgreSQL: constraints, SQL filters, reports, concurrency.

WARNING: setUp runs db/schema.sql which DROPS the tables. Use a test database
(TEST_DATABASE_URL), not one holding data you care about.
"""

import threading
import time
import unittest

import psycopg
import psycopg.errors

from app.db import create_pool
from app.repositories.pg_category_repository import PgCategoryRepository
from app.repositories.pg_product_repository import PgProductRepository
from core.errors import Conflict, ValidationError
from scripts.init_db import init_database
from tests.helpers import PostgresTestCase


class PostgresTests(PostgresTestCase):
    def names(self, query):
        """Return (list of product names, pagination) for GET /products?query."""
        status, _, body = self.client.get("/products?" + query)
        self.assertEqual(status, 200, body)
        result = []
        for item in body["data"]:
            result.append(item["name"])
        return result, body["pagination"]

    def test_health_reports_database(self):
        status, _, body = self.client.get("/health")
        self.assertEqual(status, 200)
        self.assertEqual(body["status"], "ok")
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
                items.append(
                    {
                        "name": name,
                        "description": None,
                        "price": 1,
                        "stock": 1,
                        "category_id": category_id,
                    }
                )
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
        self.make_product(
            name="Pricey", price="30.00", stock=1, category_id=books["id"]
        )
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
        self.assertEqual(body["data"]["product_count"], 3)
        self.assertEqual(body["data"]["min_price"], 10.0)
        self.assertEqual(body["data"]["max_price"], 30.0)
        self.assertEqual(body["data"]["avg_price"], 20.0)

    def test_sql_injection_attempt_is_just_text(self):
        self.make_product(name="Normal", price=1)
        status, _, body = self.client.get(
            "/products?search=" + "%27%3B%20DROP%20TABLE%20products%3B--"
        )
        self.assertEqual(status, 200)
        self.assertEqual(body["pagination"]["total"], 0)
        status, _, body = self.client.get("/products")
        self.assertEqual(body["pagination"]["total"], 1)

    # ---- database constraints: the last line of defence behind validation ----

    def test_database_rejects_negative_price(self):
        with psycopg.connect(self.database_url) as conn:
            with self.assertRaises(psycopg.errors.CheckViolation):
                conn.execute("INSERT INTO products (name, price) VALUES ('Bad', -1)")

    def test_database_rejects_negative_stock(self):
        with psycopg.connect(self.database_url) as conn:
            with self.assertRaises(psycopg.errors.CheckViolation):
                conn.execute(
                    "INSERT INTO products (name, price, stock) VALUES ('Bad', 1, -5)"
                )

    def test_database_restricts_deleting_category_with_products(self):
        books = self.make_category("Books")
        self.make_product(category_id=books["id"])
        with psycopg.connect(self.database_url) as conn:
            # ON DELETE RESTRICT raises RestrictViolation (a sibling of ForeignKeyViolation).
            with self.assertRaises(psycopg.errors.RestrictViolation):
                conn.execute("DELETE FROM categories WHERE id = %s", (books["id"],))

    def test_category_repository_delete_with_products_is_conflict(self):
        # Skip the service count check: the database restriction must become a 409.
        books = self.make_category("Books")
        self.make_product(category_id=books["id"])
        pool = create_pool(self.settings)
        try:
            with self.assertRaises(Conflict):
                PgCategoryRepository(pool).delete(books["id"])
        finally:
            pool.close()

    def test_category_repository_duplicate_name_is_conflict(self):
        # Call the repository directly: the unique index is what stops the duplicate.
        pool = create_pool(self.settings)
        try:
            repo = PgCategoryRepository(pool)
            repo.create({"name": "Toys", "description": None})
            with self.assertRaises(Conflict):
                repo.create({"name": "Toys", "description": None})
        finally:
            pool.close()

    # ---- filters ----

    def test_like_wildcards_match_only_themselves(self):
        self.make_product(name="100% cotton")
        self.make_product(name="a_b")
        self.make_product(name="axb")
        self.assertEqual(self.names("search=%25")[0], ["100% cotton"])
        self.assertEqual(self.names("search=_")[0], ["a_b"])
        self.assertEqual(self.names("search=a_b")[0], ["a_b"])  # not "axb"

    def test_each_filter(self):
        books = self.make_category("Books")
        toys = self.make_category("Toys")
        self.make_product(name="Alpha", price="5.00", stock=0, category_id=books["id"])
        self.make_product(
            name="Bravo",
            price="15.00",
            stock=3,
            category_id=books["id"],
            description="A Red thing",
        )
        self.make_product(
            name="Charlie", price="25.00", stock=7, category_id=toys["id"]
        )
        self.make_product(name="Delta", price="35.00", stock=1)

        self.assertEqual(
            self.names("category_id=%d&sort=name" % toys["id"])[0], ["Charlie"]
        )
        self.assertEqual(self.names("min_price=25&sort=name")[0], ["Charlie", "Delta"])
        self.assertEqual(self.names("max_price=15&sort=name")[0], ["Alpha", "Bravo"])
        self.assertEqual(
            self.names("min_price=15&max_price=25&sort=name")[0], ["Bravo", "Charlie"]
        )
        self.assertEqual(
            self.names("in_stock=true&sort=name")[0], ["Bravo", "Charlie", "Delta"]
        )
        self.assertEqual(self.names("in_stock=false")[0], ["Alpha"])
        self.assertEqual(
            self.names("search=red")[0], ["Bravo"]
        )  # case-insensitive, description
        self.assertEqual(
            self.names("search=CHAR")[0], ["Charlie"]
        )  # case-insensitive, name
        self.assertEqual(
            self.names("category_id=%d&in_stock=true" % books["id"])[0], ["Bravo"]
        )

    def test_each_sort_column_both_directions(self):
        # Created in this order, so created_at ascending is Mango, Apple, Cherry.
        self.make_product(name="Mango", price="20.00")
        self.make_product(name="Apple", price="30.00")
        self.make_product(name="Cherry", price="10.00")
        expected = {
            "name": ["Apple", "Cherry", "Mango"],
            "price": ["Cherry", "Mango", "Apple"],
            "created_at": ["Mango", "Apple", "Cherry"],
        }
        for column in expected:
            ascending = expected[column]
            descending = list(reversed(ascending))
            self.assertEqual(self.names("sort=%s&order=asc" % column)[0], ascending)
            self.assertEqual(self.names("sort=%s&order=desc" % column)[0], descending)

    def test_page_past_the_end_is_empty_with_correct_total(self):
        for name in ("A", "B", "C"):
            self.make_product(name=name)
        status, _, body = self.client.get("/products?per_page=2&page=5")
        self.assertEqual(status, 200)
        self.assertEqual(body["data"], [])
        self.assertEqual(body["pagination"]["total"], 3)
        self.assertEqual(body["pagination"]["total_pages"], 2)

    # ---- missing ids and timestamps ----

    def test_put_patch_delete_missing_id_is_404(self):
        status, _, _ = self.client.put("/products/9999", {"name": "X", "price": 1})
        self.assertEqual(status, 404)
        status, _, _ = self.client.patch("/products/9999", {"stock": 1})
        self.assertEqual(status, 404)
        status, _, _ = self.client.delete("/products/9999")
        self.assertEqual(status, 404)

    def test_patch_changes_updated_at_but_not_created_at(self):
        product = self.make_product()
        time.sleep(0.05)  # now() must move forward between the two requests
        status, _, resp = self.client.patch(
            "/products/%d" % product["id"], {"stock": 9}
        )
        self.assertEqual(status, 200)
        patched = resp["data"]
        self.assertEqual(patched["created_at"], product["created_at"])
        self.assertGreater(
            patched["updated_at"], product["updated_at"]
        )  # ISO text sorts by time

    # ---- money ----

    def test_price_round_trips_exactly(self):
        product = self.make_product(price="19.99")
        status, _, body = self.client.get("/products/%d" % product["id"])
        self.assertEqual(status, 200)
        self.assertEqual(body["data"]["price"], 19.99)
        with psycopg.connect(self.database_url) as conn:
            row = conn.execute(
                "SELECT price::text FROM products WHERE id = %s", (product["id"],)
            ).fetchone()
        self.assertEqual(row[0], "19.99")  # stored as exact NUMERIC, no float error

    def test_three_decimal_price_is_422(self):
        status, _, body = self.client.post("/products", {"name": "X", "price": "1.005"})
        self.assertEqual(status, 422)
        self.assertIn("price", [d["field"] for d in body["error"]["details"]])

    # ---- concurrency ----

    def test_concurrent_creates_with_small_pool(self):
        # 20 requests at once share only 4 connections (pool_max=4).
        results = []
        lock = threading.Lock()

        def create_one(number):
            status, _, body = self.client.post(
                "/products", {"name": "P%d" % number, "price": 1}
            )
            with lock:
                results.append((status, body))

        threads = []
        for number in range(20):
            thread = threading.Thread(target=create_one, args=(number,))
            threads.append(thread)
            thread.start()
        for thread in threads:
            thread.join(timeout=30)

        self.assertEqual(len(results), 20)
        ids = set()
        for status, body in results:
            self.assertEqual(status, 201, body)
            ids.add(body["data"]["id"])
        self.assertEqual(len(ids), 20)
        self.assertEqual(self.names("per_page=100")[1]["total"], 20)


class SeedDataTests(PostgresTestCase):
    def setUp(self):
        super().setUp()
        init_database(
            self.database_url, seed=True
        )  # replace the empty tables with sample data

    def test_seed_reports_match_the_documented_numbers(self):
        status, _, body = self.client.get("/reports/inventory-by-category")
        self.assertEqual(status, 200)
        values = {}
        for row in body["data"]:
            values[row["category_name"]] = row["inventory_value"]
        self.assertEqual(values["Books"], 816.5)
        self.assertEqual(values["Electronics"], 2090.0)

        status, _, body = self.client.get("/reports/price-summary")
        self.assertEqual(status, 200)
        self.assertEqual(body["data"]["product_count"], 10)
        self.assertEqual(body["data"]["min_price"], 3.2)
        self.assertEqual(body["data"]["max_price"], 89.0)
        self.assertEqual(body["data"]["avg_price"], 27.23)


if __name__ == "__main__":
    unittest.main()
