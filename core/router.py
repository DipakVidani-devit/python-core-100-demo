"""Router: maps (method, path pattern) to a handler function."""

import re

from core.errors import MethodNotAllowed, NotFound


class Route:
    def __init__(self, method, pattern, handler):
        self.method = method
        self.pattern = pattern
        self.handler = handler
        # "/products/{id}" becomes the regex ^/products/(?P<id>[^/]+)$
        # shortcut: other regex characters in a pattern are not escaped, keep patterns simple.
        regex = re.sub(r"\{(\w+)\}", r"(?P<\1>[^/]+)", pattern)
        self.regex = re.compile("^" + regex + "$")


class Router:
    def __init__(self):
        self.routes = []

    def add(self, method, pattern, handler):
        self.routes.append(Route(method.upper(), pattern, handler))

    def match(self, method, path):
        """Return (handler, params). Raises NotFound or MethodNotAllowed."""
        if len(path) > 1 and path.endswith("/"):
            path = path[:-1]  # "/products/" works like "/products"
        allowed_methods = []
        for route in self.routes:
            found = route.regex.match(path)
            if found is None:
                continue
            if route.method == method.upper():
                return route.handler, found.groupdict()
            if route.method not in allowed_methods:
                allowed_methods.append(route.method)
        # Path exists but not for this method -> 405, otherwise 404.
        if allowed_methods:
            raise MethodNotAllowed(allowed_methods)
        raise NotFound("No route for " + path)
