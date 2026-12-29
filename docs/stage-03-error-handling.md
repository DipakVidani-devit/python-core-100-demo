# Stage 3: Error Handling

## Objective and purpose

Real APIs fail in many ways: bad JSON, missing rows, duplicate names, bugs. A framework needs one consistent way to turn each failure into an HTTP response, without leaking internals. This stage shows that mechanism.

## Concepts introduced

- **Exception as control flow**: any code can `raise NotFound(...)` and stop right there. A single catch-all upstream converts it into a response.
- **Expected vs unexpected errors**: an `HTTPError` is a planned failure (client's fault, safe to explain). Any other exception is a bug (hide details, log the traceback).
- **One error shape** for every failure.
- **Error codes**: a short machine-readable string (`validation_error`) next to the human message.

## Files created or modified

| File | Role |
|---|---|
| `core/errors.py` | `HTTPError` base class and the specific subclasses. |
| `core/app.py` | `App.handle()` with the two `except` branches. |
| `core/response.py` | `error_response()` builds the JSON body. |
| `tests/test_request_response.py` | `AppHandleTests`. |

## Step-by-step implementation explanation

### Step 1: a base error that carries HTTP information

```python
class HTTPError(Exception):
    def __init__(self, status, code, message, details=None, headers=None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.details = details
        self.headers = headers or {}
```

An `HTTPError` knows its status number, a short `code`, a `message`, optional `details` (often a dict of field errors), and optional extra response `headers`.

### Step 2: small subclasses, one per situation

| Class | Status | `code` | Used by |
|---|---|---|---|
| `BadRequest` | 400 | `bad_request` | `Request.json()` on invalid or empty body |
| `NotFound` | 404 | `not_found` | router (no route), services (row missing) |
| `MethodNotAllowed` | 405 | `method_not_allowed` | router, also sets `Allow` header |
| `Conflict` | 409 | `conflict` | duplicate category name, deleting a category that has products |
| `PayloadTooLarge` | 413 | `payload_too_large` | defined in `core/errors.py` (the server builds the 413 reply itself with `error_response`) |
| `ValidationError` | 422 | `validation_error` | validators, `parse_int` |
| `NotImplementedYet` | 501 | `not_implemented` | reports in JSON mode |
| `ServiceUnavailable` | 503 | `service_unavailable` | defined, exported by `core/__init__.py` |

Each subclass just fixes the status and code:

```python
class NotFound(HTTPError):
    def __init__(self, message="Not found", details=None):
        super().__init__(404, "not_found", message, details)
```

`MethodNotAllowed` is special because it builds a header and puts the allowed methods into `details`:

```python
headers = {"Allow": ", ".join(allowed_methods)}
super().__init__(405, "method_not_allowed", "Method not allowed",
                 {"allowed": allowed_methods}, headers)
```

Note: the 500 case has no class. It is produced in `App.handle` for any exception that is not an `HTTPError`.

### Step 3: the one place that catches errors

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
        return error_response(error.status, error.code, error.message,
                              error.details, error.headers)
    except Exception:
        # Unknown bug: log the traceback for us, tell the client nothing about it.
        logger.exception("Unhandled error on %s %s", request.method, request.path)
        return error_response(500, "internal_error", "Internal server error")
```

Two branches:

1. `except HTTPError`: planned failure. The client gets the status, code, message, and details that the raising code chose.
2. `except Exception`: a bug. `logger.exception` writes the full traceback to the server log. The client only sees `500` and `"Internal server error"`. Nothing about file names, SQL, or variable values leaks out.

Because the router is inside the `try`, a 404 or 405 from the router takes the same path as any other error. The type check on the handler result also lives in the `try`: returning `None` by mistake becomes a logged 500, not a crashed connection.

### Step 4: the error body

```python
data = {"error": {"code": code, "message": message, "details": details}}
```

`details` is always present (it is `null` when there is nothing to add).

## How it works internally

```text
handler code                         App.handle                       client
-------------                        ----------                       ------
raise ValidationError(..., {...})
        |  (exception travels up the call stack,
        |   through service, route, router.match...)
        +----------------------------> except HTTPError
                                             |
                                             v
                                   error_response(422, "validation_error", ...)
                                             |
                                             +--------------------->  422 + JSON

raise ZeroDivisionError (a bug)
        +----------------------------> except Exception
                                             |
                                   logger.exception(...)   (traceback in server log)
                                             |
                                   error_response(500, "internal_error", ...)
                                             +--------------------->  500 + generic JSON
```

Python unwinds the stack for you. The route code never needs `if error: return ...` checks. This is why services can simply `raise NotFound(...)`.

## How components communicate

```text
Router.match() --raises--> NotFound / MethodNotAllowed ---+
Request.json() --raises--> BadRequest --------------------+
validators     --raises--> ValidationError ---------------+--> App.handle --> error_response --> Response
services       --raises--> NotFound / Conflict / ... -----+
repositories   --raises--> Conflict / ValidationError ----+
anything else  --raises--> Exception -> logged, 500 -------+
```

All layers import from `core.errors`. None of them build HTTP responses for failures.

## Practical examples

Unknown route (404):

```bash
curl.exe -s http://127.0.0.1:8000/nope
```

```json
{"error": {"code": "not_found", "message": "No route for /nope", "details": null}}
```

Validation failure (422) with field details:

```bash
curl.exe -s -X POST http://127.0.0.1:8000/products -H "Content-Type: application/json" -d "@bad.json"
```

where `bad.json` contains `{"price": -1, "stock": true}`:

```json
{"error": {"code": "validation_error", "message": "Validation failed", "details": {"name": "is required", "price": "must be >= 0", "stock": "must be an integer"}}}
```

Conflict (409), deleting a category that still has products:

```bash
curl.exe -s -X DELETE http://127.0.0.1:8000/categories/1
```

```json
{"error": {"code": "conflict", "message": "Category still has products", "details": {"id": 1, "product_count": 1}}}
```

Not implemented (501), reports while `STORAGE=json`:

```bash
curl.exe -s http://127.0.0.1:8000/reports/low-stock
```

```json
{"error": {"code": "not_implemented", "message": "Reports need STORAGE=postgres; they are not available with STORAGE=json", "details": null}}
```

An unexpected exception returns:

```json
{"error": {"code": "internal_error", "message": "Internal server error", "details": null}}
```

and the server log shows the traceback.

## Testing instructions

`tests/test_request_response.py`, class `AppHandleTests` (builds a tiny `App` with handlers that raise):

- `test_success`
- `test_path_params_set`
- `test_http_error_shape`
- `test_not_found_and_405`
- `test_unknown_exception_is_500_without_details`
- `test_handler_must_return_response`

```bash
python -m unittest tests.test_request_response.AppHandleTests -v
```

`tests/api_cases.py` also checks real status codes end to end (`test_unknown_route_404`, `test_method_not_allowed_405`, `test_category_duplicate_name_is_409`, `test_invalid_json_400`, and others).

## Limitations and possible improvements

- Only one global error handler. There are no per-route error handlers.
- Error `code` values are plain strings with no central registry or documentation endpoint.
- Messages are English only.
- 500 responses carry no request ID, so matching a client report to a log line relies on the time and path.
- `PayloadTooLarge` and `ServiceUnavailable` exist but the code paths that use them differ: the server builds the 413 reply directly, and the health route builds its own 503 body (see stage 8).
- A real framework would also handle `KeyboardInterrupt` and shutdown cleanly inside the server loop.

## Express.js comparison

| Idea | Express | This project |
|---|---|---|
| Signal an error | `next(err)` or `throw` in async code | `raise NotFound(...)` |
| Central handler | `app.use((err, req, res, next) => ...)` | `except` branches in `App.handle` |
| Status on error object | `err.status` (convention) | `HTTPError.status` (enforced by base class) |
| Unknown bug | default handler prints stack in dev | logged, client gets generic 500 |
| 404 | middleware at end of the stack | `NotFound` raised by `Router.match` |

In Express, forgetting `next(err)` in an async handler can leave a request hanging. In this framework, raising is enough because the exception propagates to `App.handle`.
