"""Response object and JSON helpers."""

import json
from datetime import date
from decimal import Decimal


class Response:
    # body is bytes, headers is a plain dict (like res.status().set().send() in Express)
    def __init__(self, status=200, body=b"", headers=None):
        self.status = status
        self.body = body
        self.headers = headers or {}


class AppJSONEncoder(json.JSONEncoder):
    """json.dumps cannot handle Decimal or datetime by default; this adds them."""

    def default(self, value):
        if isinstance(value, Decimal):
            # shortcut: Decimal becomes float so clients get a plain JSON number;
            # float can lose precision on huge values, use str(value) if you need exact money.
            return float(value)
        if isinstance(value, date):  # datetime is a subclass of date
            return value.isoformat()
        return super().default(value)


def json_response(data, status=200, headers=None):
    body = json.dumps(data, cls=AppJSONEncoder, ensure_ascii=False).encode("utf-8")
    all_headers = {"Content-Type": "application/json; charset=utf-8"}
    if headers:
        all_headers.update(headers)
    return Response(status, body, all_headers)


def error_response(status, code, message, details=None, headers=None):
    # Every error in the API has this exact shape.
    data = {"error": {"code": code, "message": message, "details": details}}
    return json_response(data, status, headers)
