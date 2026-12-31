"""Test helpers: run the real server in a background thread and call it with urllib.

PostgresTestCase is the base class for every test that needs the database.
WARNING: its setUp runs db/schema.sql which DROPS the tables. Use a test database
(TEST_DATABASE_URL), not one holding data you care about.
"""

import json
import os
import threading
import unittest
import urllib.error
import urllib.request

import psycopg

from app.config import Settings
from app.main import create_app
from core.config import load_env_file
from core.server import make_server
from scripts.init_db import ROOT, init_database

load_env_file(os.path.join(ROOT, ".env"))
DATABASE_URL = os.environ.get("TEST_DATABASE_URL") or os.environ.get("DATABASE_URL")

# The reachability check runs once and the answer is reused by every test class.
_database_error = None
_database_checked = False


def database_error():
    """Return None if the test database answers, otherwise a short reason text."""
    global _database_error, _database_checked
    if _database_checked:
        return _database_error
    _database_checked = True
    if not DATABASE_URL:
        _database_error = "no TEST_DATABASE_URL or DATABASE_URL is set"
        return _database_error
    try:
        psycopg.connect(DATABASE_URL, connect_timeout=3).close()
    except psycopg.Error as error:
        _database_error = str(error).strip()
    return _database_error


class ApiClient:
    def __init__(self, base_url):
        self.base_url = base_url

    def request(self, method, path, body=None, raw_body=None):
        """Return (status, headers, parsed_json_or_None). body is encoded as JSON."""
        data = raw_body
        if body is not None:
            data = json.dumps(body).encode("utf-8")
        request = urllib.request.Request(self.base_url + path, data=data, method=method)
        if data is not None:
            request.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                status, headers, text = (
                    response.status,
                    response.headers,
                    response.read(),
                )
        except urllib.error.HTTPError as error:
            status, headers, text = error.code, error.headers, error.read()
        parsed = json.loads(text) if text else None
        return status, headers, parsed

    def get(self, path):
        return self.request("GET", path)

    def post(self, path, body):
        return self.request("POST", path, body)

    def put(self, path, body):
        return self.request("PUT", path, body)

    def patch(self, path, body):
        return self.request("PATCH", path, body)

    def delete(self, path):
        return self.request("DELETE", path)


class RunningServer:
    """Starts `app` on a free port. Call stop() when done."""

    def __init__(self, app):
        self.server = make_server(app, "127.0.0.1", 0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        port = self.server.server_address[1]
        self.client = ApiClient("http://127.0.0.1:%d" % port)

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)


class PostgresTestCase(unittest.TestCase):
    """Starts a fresh empty database and a running server for every test."""

    pool_max = 4

    @classmethod
    def setUpClass(cls):
        reason = database_error()
        if reason is not None:
            # Fail loudly: a silently skipped DB test would hide real problems.
            raise RuntimeError(
                "PostgreSQL not reachable. Set TEST_DATABASE_URL (or DATABASE_URL) in .env "
                "to a test database that may be wiped. Reason: " + reason
            )

    def setUp(self):
        self.database_url = DATABASE_URL
        init_database(DATABASE_URL, seed=False)  # fresh empty tables for every test
        self.settings = Settings(
            database_url=DATABASE_URL, pool_min=1, pool_max=self.pool_max
        )
        app, self.cleanup = create_app(self.settings)
        self.running = RunningServer(app)
        self.client = self.running.client

    def tearDown(self):
        self.running.stop()
        self.cleanup()

    def make_category(self, name):
        status, _, body = self.client.post("/categories", {"name": name})
        self.assertEqual(status, 201)
        return body["data"]

    def make_product(self, **fields):
        data = {"name": "Thing", "price": 10}
        data.update(fields)
        status, _, body = self.client.post("/products", data)
        self.assertEqual(status, 201, body)
        return body["data"]
