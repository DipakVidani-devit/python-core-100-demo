"""HTTP behaviour tests (CRUD, validation, errors, bulk, filters) against real PostgreSQL."""

import unittest

from tests.helpers import PostgresTestCase


class ApiTests(PostgresTestCase):
    def test_category_crud(self):
        category = self.make_category("Books")
        self.assertEqual(category["name"], "Books")
        category_id = category["id"]

        status, _, body = self.client.get("/categories/%d" % category_id)
        self.assertEqual(status, 200)
        self.assertEqual(body["data"]["name"], "Books")

        status, _, body = self.client.put(
            "/categories/%d" % category_id, {"name": "Novels", "description": "Fiction"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(body["data"]["name"], "Novels")
        self.assertEqual(body["data"]["description"], "Fiction")

        status, _, body = self.client.get("/categories")
        self.assertEqual(status, 200)
        self.assertEqual(body["pagination"]["total"], 1)
        self.assertEqual(body["data"][0]["name"], "Novels")

        status, _, _ = self.client.delete("/categories/%d" % category_id)
        self.assertEqual(status, 200)
        status, _, body = self.client.get("/categories/%d" % category_id)
        self.assertEqual(status, 404)
        self.assertEqual(body["error"]["code"], "NOT_FOUND")

    def test_category_duplicate_name_is_409(self):
        self.make_category("Toys")
        status, _, body = self.client.post("/categories", {"name": "Toys"})
        self.assertEqual(status, 409)
        self.assertEqual(body["error"]["code"], "CONFLICT")

    def test_category_validation_422(self):
        status, _, body = self.client.post("/categories", {"name": "   "})
        self.assertEqual(status, 422)
        self.assertIn("name", [d["field"] for d in body["error"]["details"]])

    def test_delete_category_with_products_is_409(self):
        category = self.make_category("Food")
        self.make_product(category_id=category["id"])
        status, _, body = self.client.delete("/categories/%d" % category["id"])
        self.assertEqual(status, 409)
        self.assertEqual(body["error"]["code"], "CONFLICT")

    def test_product_crud(self):
        product = self.make_product(name="  Pen  ", price="1.50", stock=5)
        self.assertEqual(product["name"], "Pen")
        self.assertEqual(product["price"], 1.5)
        product_id = product["id"]

        status, _, body = self.client.get("/products/%d" % product_id)
        self.assertEqual(status, 200)
        self.assertEqual(body["data"]["stock"], 5)

        status, _, body = self.client.put(
            "/products/%d" % product_id, {"name": "Pencil", "price": 2}
        )
        self.assertEqual(status, 200)
        self.assertEqual(body["data"]["name"], "Pencil")
        self.assertEqual(
            body["data"]["stock"], 0
        )  # PUT resets omitted fields to defaults

        status, _, body = self.client.patch("/products/%d" % product_id, {"stock": 9})
        self.assertEqual(status, 200)
        self.assertEqual(body["data"]["stock"], 9)
        self.assertEqual(
            body["data"]["name"], "Pencil"
        )  # PATCH leaves other fields alone

        status, _, _ = self.client.delete("/products/%d" % product_id)
        self.assertEqual(status, 200)
        status, _, _ = self.client.get("/products/%d" % product_id)
        self.assertEqual(status, 404)
        status, _, _ = self.client.delete("/products/%d" % product_id)
        self.assertEqual(status, 404)

    def test_product_validation_422(self):
        status, _, body = self.client.post("/products", {"price": -1, "stock": True})
        self.assertEqual(status, 422)
        details = [d["field"] for d in body["error"]["details"]]
        self.assertIn("name", details)
        self.assertIn("price", details)
        self.assertIn("stock", details)

    def test_product_unknown_category_422(self):
        status, _, body = self.client.post(
            "/products", {"name": "X", "price": 1, "category_id": 999}
        )
        self.assertEqual(status, 422)
        self.assertIn("category_id", [d["field"] for d in body["error"]["details"]])

    def test_patch_empty_body_422(self):
        product = self.make_product()
        status, _, _ = self.client.patch("/products/%d" % product["id"], {})
        self.assertEqual(status, 422)

    def test_filters_sort_pagination(self):
        books = self.make_category("Books")
        toys = self.make_category("Toys")
        self.make_product(name="Alpha", price="5.00", stock=0, category_id=books["id"])
        self.make_product(
            name="Bravo",
            price="15.00",
            stock=3,
            category_id=books["id"],
            description="a red thing",
        )
        self.make_product(
            name="Charlie", price="25.00", stock=7, category_id=toys["id"]
        )
        self.make_product(name="Delta", price="35.00", stock=1)

        def names(query):
            status, _, body = self.client.get("/products?" + query)
            self.assertEqual(status, 200, body)
            result = []
            for item in body["data"]:
                result.append(item["name"])
            return result, body["pagination"]

        self.assertEqual(
            names("category_id=%d&sort=name" % books["id"])[0], ["Alpha", "Bravo"]
        )
        self.assertEqual(
            names("min_price=10&max_price=30&sort=name")[0], ["Bravo", "Charlie"]
        )
        self.assertEqual(names("in_stock=false")[0], ["Alpha"])
        self.assertEqual(
            names("in_stock=true&sort=name")[0], ["Bravo", "Charlie", "Delta"]
        )
        self.assertEqual(names("search=RED")[0], ["Bravo"])
        self.assertEqual(
            names("sort=price&order=desc")[0], ["Delta", "Charlie", "Bravo", "Alpha"]
        )

        page_names, meta = names("sort=name&per_page=3&page=2")
        self.assertEqual(page_names, ["Delta"])
        self.assertEqual(meta, {"page": 2, "per_page": 3, "total": 4, "total_pages": 2})

    def test_invalid_query_params(self):
        for query in (
            "page=abc",
            "sort=bogus",
            "order=up",
            "min_price=x",
            "per_page=1000",
            "in_stock=maybe",
            "category_id=abc",
        ):
            status, _, body = self.client.get("/products?" + query)
            self.assertIn(status, (400, 422), query)
            self.assertEqual(body["error"]["code"], "VALIDATION_ERROR")
            self.assertIsNotNone(body["error"]["details"])

    def test_bulk_create(self):
        items = [{"name": "A", "price": 1}, {"name": "B", "price": 2}]
        status, _, body = self.client.post("/products/bulk", items)
        self.assertEqual(status, 201)
        self.assertEqual(body["count"], 2)
        status, _, body = self.client.get("/products")
        self.assertEqual(body["pagination"]["total"], 2)

    def test_bulk_is_all_or_nothing(self):
        items = [
            {"name": "A", "price": 1},
            {"name": "B", "price": 2},
            {"name": "C", "price": -5},
        ]
        status, _, body = self.client.post("/products/bulk", items)
        self.assertEqual(status, 422)
        self.assertTrue(body["error"]["details"][0]["field"].startswith("items[2]"))
        # a valid-looking item with an unknown category also fails everything
        items = [
            {"name": "A", "price": 1},
            {"name": "B", "price": 2, "category_id": 999},
        ]
        status, _, _ = self.client.post("/products/bulk", items)
        self.assertEqual(status, 422)
        status, _, body = self.client.get("/products")
        self.assertEqual(body["pagination"]["total"], 0)

    def test_bulk_needs_array(self):
        status, _, _ = self.client.post("/products/bulk", {"name": "A", "price": 1})
        self.assertEqual(status, 422)

    def test_unknown_route_404(self):
        status, _, body = self.client.get("/nope")
        self.assertEqual(status, 404)
        self.assertEqual(body["error"]["code"], "NOT_FOUND")
        self.assertNotIn("details", body["error"])

    def test_method_not_allowed_405(self):
        status, headers, body = self.client.request("DELETE", "/products")
        self.assertEqual(status, 405)
        self.assertEqual(body["error"]["code"], "METHOD_NOT_ALLOWED")
        allow = headers["Allow"]
        self.assertIn("GET", allow)
        self.assertIn("POST", allow)

    def test_invalid_json_400(self):
        status, _, body = self.client.request(
            "POST", "/products", raw_body=b"{not json"
        )
        self.assertEqual(status, 400)
        self.assertEqual(body["error"]["code"], "BAD_REQUEST")

    def test_missing_body_400(self):
        status, _, _ = self.client.request("POST", "/products")
        self.assertEqual(status, 400)

    def test_body_too_large_413(self):
        big = b'{"name": "' + b"a" * (1024 * 1024 + 10) + b'"}'
        status, _, body = self.client.request("POST", "/products", raw_body=big)
        self.assertEqual(status, 413)
        self.assertEqual(body["error"]["code"], "PAYLOAD_TOO_LARGE")

    def test_bad_id_in_path(self):
        status, _, _ = self.client.get("/products/abc")
        self.assertEqual(status, 422)


if __name__ == "__main__":
    unittest.main()
