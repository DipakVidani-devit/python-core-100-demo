"""App: the object you register routes on (like `const app = express()`)."""

import logging

from core.errors import HTTPError
from core.response import Response, error_response
from core.router import Router
from core.server import make_server

logger = logging.getLogger("core.app")


class App:
    def __init__(self):
        self.router = Router()

    # Decorators, used like: @app.get("/products")  (Like app.get() in Express)
    def get(self, pattern):
        return self._decorator("GET", pattern)

    def post(self, pattern):
        return self._decorator("POST", pattern)

    def put(self, pattern):
        return self._decorator("PUT", pattern)

    def patch(self, pattern):
        return self._decorator("PATCH", pattern)

    def delete(self, pattern):
        return self._decorator("DELETE", pattern)

    def _decorator(self, method, pattern):
        def register(handler):
            self.router.add(method, pattern, handler)
            return handler

        return register

    def handle(self, request):
        """Find the handler, call it, turn any error into a JSON response.
        This is the one place that catches errors (like Express error middleware)."""
        try:
            handler, params = self.router.match(request.method, request.path)
            request.params = params
            response = handler(request)
            if not isinstance(response, Response):
                raise TypeError(
                    "Handler must return a Response, got " + type(response).__name__
                )
            return response
        except HTTPError as error:
            return error_response(
                error.status, error.code, error.message, error.details, error.headers
            )
        except Exception:
            # Unknown bug: log the traceback for us, tell the client nothing about it.
            logger.exception("Unhandled error on %s %s", request.method, request.path)
            return error_response(500, "internal_error", "Internal server error")

    def run(self, host="127.0.0.1", port=8000):
        server = make_server(self, host, port)
        logger.info("Listening on http://%s:%s", host, server.server_address[1])
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            logger.info("Stopping")
        finally:
            server.server_close()
