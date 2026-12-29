"""Request object built by the server from the raw HTTP request."""
import json
from urllib.parse import parse_qs

from core.errors import BadRequest


class Request:
    def __init__(self, method, path, query_string="", headers=None, body=b""):
        self.method = method
        self.path = path
        self.headers = headers or {}  # header names are lowercase, e.g. "content-type"
        self.body = body              # raw bytes
        self.params = {}              # path params like {"id": "5"}, filled by the router
        self.query = self._parse_query(query_string)

    def _parse_query(self, query_string):
        # parse_qs gives {"a": ["1", "2"]}; we keep only the first value.
        # shortcut: repeated keys (?a=1&a=2) are ignored after the first, upgrade if you need lists.
        query = {}
        parsed = parse_qs(query_string, keep_blank_values=True)
        for key, values in parsed.items():
            query[key] = values[0]
        return query

    def json(self):
        # Like req.body with express.json(), but explicit. Raises 400 on bad input.
        # shortcut: Content-Type header is not checked.
        if not self.body:
            raise BadRequest("Request body is empty, send JSON")
        try:
            return json.loads(self.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise BadRequest("Request body is not valid JSON")
