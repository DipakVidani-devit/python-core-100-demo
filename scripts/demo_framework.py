"""Demo: use the core framework on its own, with no app/ code and no server.

Usage: python scripts/demo_framework.py

Shows three things from the live demo:
1. How a route pattern becomes a regex.
2. App.handle() turning a Request into a Response (no network needed).
3. A handler bug becoming a clean 500 JSON error (the traceback is logged, not sent).
"""

import os
import sys

# Make `import core` work when this file is run as a script from any folder.
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core import App, Request, json_response, setup_logging  # noqa: E402


def main():
    setup_logging("INFO")
    app = App()

    @app.get("/hello/{name}")
    def hello(request):
        return json_response({"hello": request.params["name"], "query": request.query})

    @app.get("/boom")
    def boom(request):
        return 1 / 0  # a bug on purpose

    print("1) Pattern /hello/{name} becomes regex:", app.router.routes[0].regex.pattern)

    response = app.handle(Request("GET", "/hello/asha", "lang=en"))
    print("2) GET /hello/asha?lang=en ->", response.status, response.body.decode())

    response = app.handle(Request("GET", "/missing"))
    print("3) GET /missing ->", response.status, response.body.decode())

    print("4) GET /boom (traceback below is the server log, the client never sees it):")
    response = app.handle(Request("GET", "/boom"))
    print("   ->", response.status, response.body.decode())


if __name__ == "__main__":
    main()
