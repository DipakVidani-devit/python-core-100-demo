# Stage 1: The Router and the App

## Objective and purpose

A web framework has one core job: given "GET /products/5", decide which function should run. That decision is made by the **router**. In this stage you read the smallest working version of that idea, plus the `App` object that you register routes on.

After this stage you will understand:

- how a path like `/products/{id}` becomes a regular expression,
- how the router tells "no such path" (404) apart from "wrong method" (405),
- how `@app.get("/products")` registers a function without any magic.

## Concepts introduced

- **Route**: a triple of HTTP method, path pattern, and handler function.
- **Path parameter**: the `{id}` part of `/products/{id}`. The router captures it and hands it to the handler as a string.
- **Decorator**: Python's `@something` syntax above a function. Here it is only a shortcut for "call `router.add(...)` with this function".
- **404 vs 405**: 404 means the path matches nothing. 405 means the path exists, but not for this HTTP method.

## Files created or modified

| File | Role |
|---|---|
| `core/router.py` | `Route` and `Router` classes. Pattern to regex, matching. |
| `core/app.py` | `App` class: `get/post/put/patch/delete` decorators, `handle()`, `run()`. |
| `core/errors.py` | `NotFound` and `MethodNotAllowed`, raised by the router (see stage 3). |
| `tests/test_router.py` | Unit tests for the router. |

## Step-by-step implementation explanation

### Step 1: turn a pattern into a regex

`Route.__init__` in `core/router.py` converts the human-friendly pattern into a compiled regular expression:

```python
# "/products/{id}" becomes the regex ^/products/(?P<id>[^/]+)$
regex = re.sub(r"\{(\w+)\}", r"(?P<\1>[^/]+)", pattern)
self.regex = re.compile("^" + regex + "$")
```

- `{id}` is replaced by `(?P<id>[^/]+)`. That is a regex **named group** called `id` that matches one or more characters that are not `/`.
- `^` and `$` force the whole path to match, so `/products/1/extra` does not match `/products/{id}`.

### Step 2: store routes in a list

```python
class Router:
    def __init__(self):
        self.routes = []

    def add(self, method, pattern, handler):
        self.routes.append(Route(method.upper(), pattern, handler))
```

Routes live in a plain list, in registration order.

### Step 3: match a request

`Router.match(method, path)` returns `(handler, params)` or raises an error:

```python
def match(self, method, path):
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
```

Walk through it:

1. A trailing slash is removed (except for `/` itself).
2. Every route is tried in order. If the path regex does not match, skip it.
3. If the path matches **and** the method matches, we are done. `found.groupdict()` returns the captured params, for example `{"id": "42"}`.
4. If the path matched but the method did not, remember that route's method. After the loop, if we remembered any, the path exists, so the answer is 405 with the list of allowed methods.
5. Otherwise it is a 404.

Path params are always **strings**. The route handlers convert them with `parse_int` (see stage 7 for `core/utils.py`).

### Step 4: the App and its decorators

`core/app.py` wraps the router so you can register routes with a decorator, like `app.get(...)` in Express:

```python
def _decorator(self, method, pattern):
    def register(handler):
        self.router.add(method, pattern, handler)
        return handler
    return register
```

Usage, from `app/routes/product_routes.py`:

```python
@app.get("/products/{id}")
def get_product(request):
    product_id = parse_int(request.params["id"], "id", 1)
    return json_response(service.get_product(product_id).to_dict())
```

`@app.get("/products/{id}")` first runs `_decorator("GET", "/products/{id}")`, which returns `register`. Python then calls `register(get_product)`. The function is stored in the router and returned unchanged.

### Step 5: dispatch in `App.handle`

```python
def handle(self, request):
    try:
        handler, params = self.router.match(request.method, request.path)
        request.params = params
        response = handler(request)
        if not isinstance(response, Response):
            raise TypeError("Handler must return a Response, got " + type(response).__name__)
        return response
    except HTTPError as error:
        ...
```

`handle` matches, stores the params on the request, calls the handler, and checks it returned a `Response`. The `except` parts are covered in stage 3.

### Registration order matters

First match wins. In `app/routes/product_routes.py`, `POST /products/bulk` is registered before `GET /products/{id}`. These do not clash because their methods differ. But `GET /products/bulk` matches the `{id}` pattern, so it goes to `get_product`, and `parse_int("bulk", "id", 1)` answers 422 ("must be an integer").

## How it works internally

```text
registration time (startup)             request time
---------------------------             ------------------------------
@app.get("/products/{id}")              GET /products/42
        |                                      |
        v                                      v
Router.add("GET", pattern, fn)          Router.match("GET", "/products/42")
        |                                      |
        v                                      v
Route: regex ^/products/(?P<id>[^/]+)$   loop over routes, try each regex
stored in Router.routes                        |
                                               v
                                        (fn, {"id": "42"})
```

The cost of `match` is linear in the number of routes. For 15 routes that is nothing. Express does something similar (it walks a stack of layers).

## How components communicate

```text
app/routes/*.py  --register-->  App  --add-->  Router  --holds-->  [Route, Route, ...]
                                  ^
        server (stage 2) --handle(request)--+
                                  |
                       router.match() -> (handler, params)
                                  |
                          handler(request) -> Response
```

- `core` never imports `app` (the framework knows nothing about products).
- `app/routes/*` call `app.get(...)` and friends to register handlers.

## Practical examples

On Windows PowerShell, use `curl.exe` (plain `curl` is an alias for another command there). Start the server first with `python -m app.main`.

A route that matches but whose row does not exist (the 404 comes from the service layer):

```bash
curl.exe -s http://127.0.0.1:8000/categories/99
```

```json
{"error": {"code": "not_found", "message": "Category 99 not found", "details": null}}
```

A router 404:

```bash
curl.exe -s -i http://127.0.0.1:8000/nope
```

```text
HTTP/1.0 404 Not Found
Content-Type: application/json; charset=utf-8

{"error": {"code": "not_found", "message": "No route for /nope", "details": null}}
```

Wrong method (405 with an `Allow` header):

```bash
curl.exe -s -i -X DELETE http://127.0.0.1:8000/products
```

```text
HTTP/1.0 405 Method Not Allowed
Content-Type: application/json; charset=utf-8
Allow: GET, POST

{"error": {"code": "method_not_allowed", "message": "Method not allowed", "details": {"allowed": ["GET", "POST"]}}}
```

Trailing slash: `curl.exe -s http://127.0.0.1:8000/health/` behaves the same as `/health`.

## Testing instructions

`tests/test_router.py`, class `RouterTests`:

- `test_exact_match`, `test_method_picks_handler`
- `test_path_params` (including two params in `/orders/{order_id}/items/{item_id}`)
- `test_trailing_slash`
- `test_unknown_path_is_not_found`
- `test_wrong_method_is_405_with_allow`

```bash
python -m unittest tests.test_router -v
```

The full API tests in `tests/test_api.py` (`test_unknown_route_404`, `test_method_not_allowed_405`; they need PostgreSQL) check the same behavior through a real HTTP server.

## Limitations and possible improvements

- Linear scan of routes. A trie or per-method dictionary would be faster for hundreds of routes.
- Regex characters other than `{name}` are not escaped (see the `shortcut:` comment in `Route`). A pattern such as `/files/a.b` would treat `.` as "any character".
- Path params are always strings. There is no `{id:int}` syntax.
- No route groups or prefixes (Express has `express.Router()` with `app.use("/products", router)`). Here each `register_*_routes` function repeats the full path.
- No middleware chain. Only one global error handler exists (stage 3).
- Only GET, POST, PUT, PATCH and DELETE exist. HEAD and OPTIONS are not handled (the server answers 501 with an HTML page, see stage 2).

## Express.js comparison

| Idea | Express | This project |
|---|---|---|
| Register a route | `app.get("/products/:id", fn)` | `@app.get("/products/{id}")` decorator |
| Path param syntax | `:id` | `{id}` |
| Read the param | `req.params.id` | `request.params["id"]` |
| Matching | `path-to-regexp` library | `re.sub` into a named-group regex |
| Wrong method | falls through to 404 by default | 405 with `Allow` header |
| Routers/prefixes | `express.Router()` | not implemented |
| Handler signature | `(req, res, next)` | `(request)`, and it **returns** a `Response` |

The biggest difference: Express handlers write to `res`. Here a handler returns a value, and `App.handle` checks that it is a `Response`.
