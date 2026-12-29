import unittest

from core.errors import MethodNotAllowed, NotFound
from core.router import Router


def handler_a(request):
    return "a"


def handler_b(request):
    return "b"


class RouterTests(unittest.TestCase):
    def setUp(self):
        self.router = Router()
        self.router.add("GET", "/products", handler_a)
        self.router.add("POST", "/products", handler_b)
        self.router.add("GET", "/products/{id}", handler_a)
        self.router.add("GET", "/orders/{order_id}/items/{item_id}", handler_a)

    def test_exact_match(self):
        handler, params = self.router.match("GET", "/products")
        self.assertIs(handler, handler_a)
        self.assertEqual(params, {})

    def test_method_picks_handler(self):
        handler, _ = self.router.match("POST", "/products")
        self.assertIs(handler, handler_b)

    def test_path_params(self):
        _, params = self.router.match("GET", "/products/42")
        self.assertEqual(params, {"id": "42"})
        _, params = self.router.match("GET", "/orders/7/items/9")
        self.assertEqual(params, {"order_id": "7", "item_id": "9"})

    def test_trailing_slash(self):
        handler, _ = self.router.match("GET", "/products/")
        self.assertIs(handler, handler_a)

    def test_unknown_path_is_not_found(self):
        with self.assertRaises(NotFound):
            self.router.match("GET", "/nothing")
        with self.assertRaises(NotFound):
            self.router.match("GET", "/products/1/extra")

    def test_wrong_method_is_405_with_allow(self):
        with self.assertRaises(MethodNotAllowed) as context:
            self.router.match("DELETE", "/products")
        self.assertEqual(context.exception.status, 405)
        self.assertEqual(context.exception.headers["Allow"], "GET, POST")


if __name__ == "__main__":
    unittest.main()
