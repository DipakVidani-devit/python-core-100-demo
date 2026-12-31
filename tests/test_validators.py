import unittest
from decimal import Decimal

from app.validators import category_validator, product_validator
from core.errors import ValidationError


class ProductValidatorTests(unittest.TestCase):
    def test_create_ok_with_defaults(self):
        clean = product_validator.validate_create({"name": "  Pen ", "price": "1.5"})
        self.assertEqual(
            clean,
            {
                "name": "Pen",
                "description": None,
                "price": Decimal("1.5"),
                "stock": 0,
                "category_id": None,
            },
        )

    def test_create_collects_all_errors(self):
        with self.assertRaises(ValidationError) as context:
            product_validator.validate_create(
                {"price": -1, "stock": -2, "category_id": "x", "color": "red"}
            )
        details = context.exception.details
        self.assertEqual(context.exception.status, 422)
        for field in ("name", "price", "stock", "category_id", "color"):
            self.assertIn(field, details)

    def test_bad_values(self):
        bad_inputs = [
            {"name": "x", "price": True},
            {"name": "x", "price": "abc"},
            {"name": "x", "price": 1.234},
            {"name": "x", "price": 10**9},
            {"name": "x", "price": 1, "stock": True},
            {"name": "x", "price": 1, "stock": 1.5},
            {"name": "x", "price": 1, "category_id": True},
            {"name": "x", "price": 1, "category_id": 0},
            {"name": "   ", "price": 1},
            {"name": "x" * 201, "price": 1},
            {"name": "x", "price": 1, "description": 5},
            ["not", "an", "object"],
        ]
        for data in bad_inputs:
            with self.assertRaises(ValidationError, msg=str(data)):
                product_validator.validate_create(data)

    def test_zero_price_and_null_category_ok(self):
        clean = product_validator.validate_create(
            {"name": "Free", "price": 0, "category_id": None}
        )
        self.assertEqual(clean["price"], Decimal("0"))

    def test_update_requires_full_body(self):
        with self.assertRaises(ValidationError):
            product_validator.validate_update({"name": "only name"})

    def test_patch_partial(self):
        self.assertEqual(product_validator.validate_patch({"stock": 4}), {"stock": 4})
        self.assertEqual(
            product_validator.validate_patch({"category_id": None}),
            {"category_id": None},
        )
        with self.assertRaises(ValidationError):
            product_validator.validate_patch({})
        with self.assertRaises(ValidationError):
            product_validator.validate_patch({"price": -1})

    def test_bulk_reports_item_index(self):
        with self.assertRaises(ValidationError) as context:
            product_validator.validate_bulk([{"name": "a", "price": 1}, {"name": "b"}])
        self.assertIn("items[1]", context.exception.details)
        self.assertNotIn("items[0]", context.exception.details)

    def test_list_query_defaults(self):
        options = product_validator.validate_list_query({})
        self.assertEqual(options["sort"], "created_at")
        self.assertEqual(options["order"], "asc")
        self.assertEqual(
            (options["page"], options["per_page"], options["offset"]), (1, 10, 0)
        )
        self.assertEqual(options["filters"], {})

    def test_list_query_filters(self):
        options = product_validator.validate_list_query(
            {
                "category_id": "2",
                "min_price": "5",
                "max_price": "9.5",
                "in_stock": "true",
                "search": " pen ",
                "sort": "price",
                "order": "desc",
            }
        )
        self.assertEqual(
            options["filters"],
            {
                "category_id": 2,
                "min_price": Decimal("5"),
                "max_price": Decimal("9.5"),
                "in_stock": True,
                "search": "pen",
            },
        )

    def test_list_query_errors(self):
        with self.assertRaises(ValidationError) as context:
            product_validator.validate_list_query(
                {"sort": "bogus", "in_stock": "x", "min_price": "9", "max_price": "1"}
            )
        details = context.exception.details
        self.assertIn("sort", details)
        self.assertIn("in_stock", details)
        self.assertIn("max_price", details)
        with self.assertRaises(ValidationError):
            product_validator.validate_list_query({"page": "abc"})


class CategoryValidatorTests(unittest.TestCase):
    def test_ok(self):
        clean = category_validator.validate_create(
            {"name": " Books ", "description": " "}
        )
        self.assertEqual(clean, {"name": "Books", "description": None})

    def test_errors(self):
        with self.assertRaises(ValidationError) as context:
            category_validator.validate_create({"description": 5})
        self.assertIn("name", context.exception.details)
        self.assertIn("description", context.exception.details)
        with self.assertRaises(ValidationError):
            category_validator.validate_create({"name": "x" * 101})


if __name__ == "__main__":
    unittest.main()
