import json
import unittest
from datetime import date, datetime, timezone
from decimal import Decimal

from core import App, NotFound, Request, Response, json_response
from core.errors import BadRequest, Conflict
from core.utils import build_pagination_meta, parse_int, parse_pagination
from core.errors import ValidationError


class RequestTests(unittest.TestCase):
    def test_query_takes_first_value(self):
        request = Request("GET", "/x", "a=1&a=2&b=hello%20world&c=")
        self.assertEqual(request.query, {"a": "1", "b": "hello world", "c": ""})

    def test_json_ok(self):
        request = Request("POST", "/x", body=b'{"name": "caf\xc3\xa9"}')
        self.assertEqual(request.json(), {"name": "café"})

    def test_json_invalid_is_400(self):
        with self.assertRaises(BadRequest):
            Request("POST", "/x", body=b"{oops").json()
        with self.assertRaises(BadRequest):
            Request("POST", "/x", body=b"\xff\xfe").json()

    def test_json_empty_is_400(self):
        with self.assertRaises(BadRequest):
            Request("POST", "/x", body=b"").json()


class ResponseTests(unittest.TestCase):
    def test_json_response_encodes_special_types(self):
        data = {
            "price": Decimal("9.99"),
            "day": date(2024, 1, 2),
            "when": datetime(2024, 1, 2, 3, 4, 5, tzinfo=timezone.utc),
        }
        response = json_response(data, 201)
        self.assertEqual(response.status, 201)
        self.assertEqual(
            response.headers["Content-Type"], "application/json; charset=utf-8"
        )
        self.assertEqual(
            json.loads(response.body),
            {
                "price": 9.99,
                "day": "2024-01-02",
                "when": "2024-01-02T03:04:05+00:00",
            },
        )

    def test_unknown_type_still_fails(self):
        with self.assertRaises(TypeError):
            json_response({"x": object()})


class AppHandleTests(unittest.TestCase):
    def setUp(self):
        self.app = App()

        @self.app.get("/ok")
        def ok(request):
            return json_response({"ok": True})

        @self.app.get("/items/{id}")
        def item(request):
            return json_response({"id": request.params["id"]})

        @self.app.get("/missing")
        def missing(request):
            raise NotFound("thing is gone")

        @self.app.get("/conflict")
        def conflict(request):
            raise Conflict("clash", {"field": "name"})

        @self.app.get("/boom")
        def boom(request):
            raise RuntimeError("secret internal detail")

        @self.app.get("/bad-return")
        def bad_return(request):
            return {"not": "a response"}

    def call(self, method, path):
        return self.app.handle(Request(method, path))

    def test_success(self):
        response = self.call("GET", "/ok")
        self.assertIsInstance(response, Response)
        self.assertEqual(response.status, 200)

    def test_path_params_set(self):
        response = self.call("GET", "/items/5")
        self.assertEqual(json.loads(response.body), {"id": "5"})

    def test_http_error_shape(self):
        response = self.call("GET", "/conflict")
        self.assertEqual(response.status, 409)
        self.assertEqual(
            json.loads(response.body),
            {
                "success": False,
                "message": "clash",
                "error": {
                    "code": "CONFLICT",
                    "details": [{"field": "field", "message": "name"}],
                },
            },
        )

    def test_not_found_and_405(self):
        self.assertEqual(self.call("GET", "/nothing").status, 404)
        response = self.call("POST", "/ok")
        self.assertEqual(response.status, 405)
        self.assertEqual(response.headers["Allow"], "GET")

    def test_unknown_exception_is_500_without_details(self):
        with self.assertLogs("core.app", level="ERROR") as logs:
            response = self.call("GET", "/boom")
        self.assertEqual(response.status, 500)
        body = json.loads(response.body)
        self.assertEqual(body["error"]["code"], "INTERNAL_ERROR")
        self.assertNotIn("secret", response.body.decode())
        self.assertIn(
            "secret internal detail", "\n".join(logs.output)
        )  # traceback is logged

    def test_handler_must_return_response(self):
        with self.assertLogs("core.app", level="ERROR"):
            response = self.call("GET", "/bad-return")
        self.assertEqual(response.status, 500)


class UtilsTests(unittest.TestCase):
    def test_parse_int(self):
        self.assertEqual(parse_int("5", "n", 1, 10), 5)
        for bad in ("abc", "0", "11", "1.5", None):
            with self.assertRaises(ValidationError):
                parse_int(bad, "n", 1, 10)

    def test_parse_pagination(self):
        self.assertEqual(parse_pagination({}), (1, 10, 0))
        self.assertEqual(parse_pagination({"page": "3", "per_page": "20"}), (3, 20, 40))
        with self.assertRaises(ValidationError):
            parse_pagination({"per_page": "101"})

    def test_pagination_meta(self):
        self.assertEqual(build_pagination_meta(1, 10, 0)["total_pages"], 0)
        self.assertEqual(build_pagination_meta(1, 10, 10)["total_pages"], 1)
        self.assertEqual(build_pagination_meta(1, 10, 11)["total_pages"], 2)


if __name__ == "__main__":
    unittest.main()
