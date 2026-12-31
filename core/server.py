"""Glue between Python's http.server and our App.

ThreadingHTTPServer starts one thread per request, so handlers must be thread safe.
"""

import logging
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from core.request import Request
from core.response import error_response

MAX_BODY_SIZE = 1024 * 1024  # 1 MB
access_logger = logging.getLogger("access")


def make_handler(app):
    class RequestHandler(BaseHTTPRequestHandler):
        # One method per HTTP verb; they all do the same thing.
        def do_GET(self):
            self.process()

        def do_POST(self):
            self.process()

        def do_PUT(self):
            self.process()

        def do_PATCH(self):
            self.process()

        def do_DELETE(self):
            self.process()

        def process(self):
            start = time.perf_counter()
            response = self.build_response()
            self.write_response(response)
            duration_ms = (time.perf_counter() - start) * 1000
            parts = urlsplit(self.path)
            access_logger.info(
                "%s %s %d %.1fms",
                self.command,
                parts.path,
                response.status,
                duration_ms,
            )

        def build_response(self):
            length_text = self.headers.get("Content-Length", "0")
            try:
                length = int(length_text)
            except ValueError:
                length = -1
            if length < 0:
                self.close_connection = True
                return error_response(
                    400, "bad_request", "Invalid Content-Length header"
                )
            if length > MAX_BODY_SIZE:
                self.drain_body(length)
                self.close_connection = True
                return error_response(
                    413,
                    "payload_too_large",
                    "Request body is too large",
                    {"max_bytes": MAX_BODY_SIZE},
                )
            body = b""
            if length > 0:
                body = self.rfile.read(length)

            headers = {}
            for name, value in self.headers.items():
                headers[name.lower()] = value
            parts = urlsplit(self.path)
            request = Request(self.command, parts.path, parts.query, headers, body)
            return app.handle(request)

        def drain_body(self, length):
            # Read and throw away the body so the client can receive our 413 reply.
            # shortcut: gives up above 10 MB, upgrade by putting a real proxy in front.
            if length > MAX_BODY_SIZE * 10:
                return
            remaining = length
            while remaining > 0:
                chunk = self.rfile.read(min(65536, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)

        def write_response(self, response):
            self.send_response(response.status)
            for name, value in response.headers.items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(response.body)))
            self.end_headers()
            self.wfile.write(response.body)

        def log_message(self, format, *args):
            pass  # silence the default stderr log, we log our own access line

    return RequestHandler


def make_server(app, host, port):
    # port 0 means "pick any free port" (used by tests): read server.server_address[1]
    server = ThreadingHTTPServer((host, port), make_handler(app))
    server.daemon_threads = True
    return server
