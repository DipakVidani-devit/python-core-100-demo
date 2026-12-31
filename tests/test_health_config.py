"""Unit tests that need no database: health 503, settings and bad DATABASE_URL handling."""

import json
import os
import unittest
from unittest import mock

from app.config import load_settings
from app.db import DatabaseConnectionError, check_connection
from app.routes.health_routes import register_health_routes
from core import App, Request


class HealthTests(unittest.TestCase):
    def call_health(self, db_check):
        app = App()
        register_health_routes(app, db_check)
        return app.handle(Request("GET", "/health"))

    def test_health_ok(self):
        response = self.call_health(lambda: 1.5)
        self.assertEqual(response.status, 200)
        self.assertEqual(
            json.loads(response.body),
            {"status": "ok", "database": {"ok": True, "latency_ms": 1.5}},
        )

    def test_health_is_503_when_database_check_fails(self):
        def broken_check():
            raise RuntimeError("database is down")

        with self.assertLogs("app.health", level="ERROR"):
            response = self.call_health(broken_check)
        self.assertEqual(response.status, 503)
        self.assertEqual(
            json.loads(response.body), {"status": "error", "database": {"ok": False}}
        )


class ConfigTests(unittest.TestCase):
    def test_missing_database_url_is_error(self):
        # An empty value counts as missing, and it beats any value from .env.
        with mock.patch.dict(os.environ, {"DATABASE_URL": ""}):
            with self.assertRaises(ValueError) as context:
                load_settings()
        self.assertIn("DATABASE_URL", str(context.exception))

    def test_settings_read_from_environment(self):
        values = {
            "DATABASE_URL": "postgresql://u:p@localhost:5432/x",
            "PORT": "9123",
            "POOL_MAX": "7",
        }
        with mock.patch.dict(os.environ, values):
            settings = load_settings()
        self.assertEqual(settings.database_url, values["DATABASE_URL"])
        self.assertEqual(settings.port, 9123)
        self.assertEqual(settings.pool_max, 7)


class BadDatabaseUrlTests(unittest.TestCase):
    """check_connection() turns every bad DATABASE_URL into one clear error."""

    def assert_clear_error(self, database_url):
        with self.assertRaises(DatabaseConnectionError) as context:
            check_connection(database_url)
        message = str(context.exception)
        self.assertIn("Cannot connect to PostgreSQL", message)
        self.assertIn("Check DATABASE_URL", message)
        return message

    def test_malformed_url(self):
        self.assert_clear_error("not a url")

    def test_unknown_scheme(self):
        self.assert_clear_error("mysql://user:pass@localhost/db")

    def test_nothing_listening_on_port(self):
        # Port 1 on localhost refuses at once, so this test stays fast.
        self.assert_clear_error("postgresql://user:pass@localhost:1/db")

    def test_password_is_not_in_the_message(self):
        message = self.assert_clear_error(
            "postgresql://user:SecretPass123@localhost:1/db"
        )
        self.assertNotIn("SecretPass123", message)


if __name__ == "__main__":
    unittest.main()
