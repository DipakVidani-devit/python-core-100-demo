"""Test helpers: run the real server in a background thread and call it with urllib."""
import json
import threading
import urllib.error
import urllib.request

from core.server import make_server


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
                status, headers, text = response.status, response.headers, response.read()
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
