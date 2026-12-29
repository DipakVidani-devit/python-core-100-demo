"""Full API tests against the real server with STORAGE=json in a temp folder."""
import os
import tempfile
import unittest

from app.config import Settings
from app.main import create_app
from tests.api_cases import ApiCases
from tests.helpers import RunningServer


class JsonApiTests(ApiCases, unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        settings = Settings(storage="json", json_data_dir=self.temp_dir.name)
        app, self.cleanup = create_app(settings)
        self.running = RunningServer(app)
        self.client = self.running.client

    def tearDown(self):
        self.running.stop()
        self.cleanup()
        self.temp_dir.cleanup()

    def test_health_shows_json_storage(self):
        status, _, body = self.client.get("/health")
        self.assertEqual(status, 200)
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["storage"], "json")

    def test_reports_are_501(self):
        for path in ("/reports/inventory-by-category", "/reports/low-stock",
                     "/reports/price-summary"):
            status, _, body = self.client.get(path)
            self.assertEqual(status, 501, path)
            self.assertEqual(body["error"]["code"], "not_implemented")
            self.assertIn("postgres", body["error"]["message"])

    def test_data_is_written_to_files(self):
        self.make_product(name="Saved", price="2.50")
        self.assertTrue(os.path.exists(os.path.join(self.temp_dir.name, "products.json")))
        self.assertFalse(os.path.exists(os.path.join(self.temp_dir.name, "products.json.tmp")))


if __name__ == "__main__":
    unittest.main()
