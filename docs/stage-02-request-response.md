# Stage 2: Request, Response and the HTTP Server

## Objective and purpose

Stage 1 decided which function to run. This stage explains how raw bytes from a TCP socket become a `Request` object, how a handler's `Response` becomes bytes again, and what keeps the server running.

## Concepts introduced

- **HTTP server**: Python's `http.server.ThreadingHTTPServer` listens on a port and creates one thread per request.
- **Request object**: a simple holder for method, path, query, headers, body, and path params.
- **Response object**: status, body bytes, headers.
- **JSON serialization**: `Decimal` and `datetime` are not JSON types, so a custom encoder is needed.
- **Body size limit**: refuse huge uploads with 413.
- **Access log**: one line per request.

## Files created or modified

| File | Role |
|---|---|
| `core/request.py` | `Request` class: parses the query string, `json()` helper. |
| `core/response.py` | `Response`, `AppJSONEncoder`, `json_response`, `error_response`. |
| `core/server.py` | `make_handler(app)`, `make_server(app, host, port)`, body limit, access log. |
| `core/app.py` | `App.run()` starts the server. |
| `tests/test_request_response.py` | `RequestTests`, `ResponseTests`. |
| `tests/helpers.py` | `RunningServer` and `ApiClient` used by the API tests. |

## Step-by-step implementation explanation

### Step 1: the Request

```python
class Request:
    def __init__(self, method, path, query_string="", headers=None, body=b""):
        self.method = method
        self.path = path
        self.headers = headers or {}  # header names are lowercase, e.g. "content-type"
        self.body = body              # raw bytes
        self.params = {}              # path params like {"id": "5"}, filled by the router
        self.query = self._parse_query(query_string)
```

- `body` stays as raw bytes. Nothing is parsed until you ask.
- `params` starts empty. `App.handle` fills it after the router matches.
- Query parsing uses `urllib.parse.parse_qs` and keeps only the first value of each key:

```python
parsed = parse_qs(query_string, keep_blank_values=True)
for key, values in parsed.items():
    query[key] = values[0]
```

So `?a=1&a=2` gives `{"a": "1"}`. A `shortcut:` comment in the file notes this.

`Request.json()` is explicit (in Express, `express.json()` parses the body for you before your handler runs):

```python
def json(self):
    if not self.body:
        raise BadRequest("Request body is empty, send JSON")
    try:
        return json.loads(self.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise BadRequest("Request body is not valid JSON")
```

Both failures become a 400 `bad_request`. The `Content-Type` header is **not** checked (a documented shortcut).

### Step 2: the Response

```python
class Response:
    def __init__(self, status=200, body=b"", headers=None):
```

`json_response(data, status=200, headers=None)` builds one:

```python
body = json.dumps(data, cls=AppJSONEncoder, ensure_ascii=False).encode("utf-8")
all_headers = {"Content-Type": "application/json; charset=utf-8"}
```

`AppJSONEncoder.default` handles what `json.dumps` cannot:

- `Decimal` becomes `float` (so `Decimal("1.50")` is sent as `1.5`).
- `date` and `datetime` become ISO 8601 text.
- Anything else still raises `TypeError` (see `test_unknown_type_still_fails`).

`error_response(status, code, message, details=None, headers=None)` gives every error the same shape:

```python
data = {"error": {"code": code, "message": message, "details": details}}
```

### Step 3: the server glue

`core/server.py` defines `make_handler(app)`, which returns a `BaseHTTPRequestHandler` subclass. The class is created inside the function so it can see `app`.

Python's handler calls `do_GET`, `do_POST`, and so on based on the HTTP verb. All five verbs do the same thing:

```python
def do_GET(self):
    self.process()
```

`process()` times the request, builds a response, writes it, and logs:

```python
def process(self):
    start = time.perf_counter()
    response = self.build_response()
    self.write_response(response)
    duration_ms = (time.perf_counter() - start) * 1000
    parts = urlsplit(self.path)
    access_logger.info("%s %s %d %.1fms", self.command, parts.path,
                       response.status, duration_ms)
```

`build_response()`:

1. Reads `Content-Length`. If it is not a number or is negative, answer 400 `Invalid Content-Length header`.
2. If it is bigger than `MAX_BODY_SIZE` (`1024 * 1024`, 1 MB), drain the body (so the client can read our reply) and answer 413 `payload_too_large` with `{"max_bytes": 1048576}` in details.
3. Read exactly that many bytes from `self.rfile`.
4. Lowercase the header names into a dict, split the URL with `urlsplit`, build `Request(...)`, and return `app.handle(request)`.

`write_response()` sends the status line, every header, then `Content-Length`, then the body bytes.

`log_message` is overridden to do nothing. This silences Python's default stderr line so only our own access log remains.

### Step 4: start the server

```python
def make_server(app, host, port):
    server = ThreadingHTTPServer((host, port), make_handler(app))
    server.daemon_threads = True
    return server
```

Port `0` means "pick any free port". Tests use it and read `server.server_address[1]`. `App.run()` calls `make_server`, then `serve_forever()`, and closes the server on Ctrl+C.

## How it works internally

```text
 TCP socket
    |
    v
ThreadingHTTPServer  -- one new thread per request -->  RequestHandler.do_GET()
                                                              |
                                                              v
                                                         process()
                                                              |
              +-----------------------------------------------+
              v
     build_response():  read Content-Length -> read body -> Request(...) -> app.handle()
              |
              v
     write_response(): status line + headers + Content-Length + body
              |
              v
     access_logger.info("GET /products 200 0.5ms")
```

Because every request runs in its own thread, any shared state must be protected with locks. (The PostgreSQL repositories in stage 6 avoid shared state: each query borrows its own connection from a pool.) The module docstring says: "handlers must be thread safe".

The server speaks HTTP/1.0 (you can see `HTTP/1.0 200 OK` in responses), so each request closes its connection.

## How components communicate

```text
client --HTTP bytes--> core/server.py --Request--> App.handle --> Router --> handler
client <--HTTP bytes-- core/server.py <--Response-- App.handle <-----------+
```

`server.py` imports `Request` and `error_response`. It does not know about routes or products. It only calls `app.handle(request)` and expects a `Response`.

## Practical examples

```bash
curl.exe -s -i http://127.0.0.1:8000/health
```

```text
HTTP/1.0 200 OK
Content-Type: application/json; charset=utf-8
Content-Length: 61

{"status": "ok", "database": {"ok": true, "latency_ms": 0.6}}
```

Invalid JSON body:

```bash
curl.exe -s -X POST http://127.0.0.1:8000/products -d "{bad"
```

```json
{"error": {"code": "bad_request", "message": "Request body is not valid JSON", "details": null}}
```

In PowerShell, quoting JSON inline is awkward. Put the JSON in a file and send it with `-d "@body.json"` (add `-H "Content-Type: application/json"`).

Query string parsing:

```bash
curl.exe -s "http://127.0.0.1:8000/products?sort=price&order=desc&per_page=5"
```

A body larger than 1 MB gives status 413 with code `payload_too_large`.

An unsupported verb such as OPTIONS is answered by Python's own handler, not ours:

```text
HTTP/1.0 501 Unsupported method ('OPTIONS')
Content-Type: text/html;charset=utf-8
```

The server console shows the access log, for example:

```text
2026-12-29 14:33:52,806 INFO access: POST /products 201 2.0ms
```

## Testing instructions

- `tests/test_request_response.py`
  - `RequestTests`: `test_query_takes_first_value`, `test_json_ok`, `test_json_invalid_is_400`, `test_json_empty_is_400`
  - `ResponseTests`: `test_json_response_encodes_special_types`, `test_unknown_type_still_fails`
- `tests/test_api.py` (run through a real server, needs PostgreSQL): `test_invalid_json_400`, `test_missing_body_400`, `test_body_too_large_413`.
- `tests/helpers.py` shows how to run the server in a background thread on port 0.

```bash
python -m unittest tests.test_request_response -v
python -m unittest tests.test_api -v   # needs PostgreSQL, see stage 6
```

## Limitations and possible improvements

- `ThreadingHTTPServer` is fine for learning, not for production load. Real deployments use a WSGI/ASGI server (gunicorn, uvicorn).
- HTTP/1.0 only: no keep-alive.
- No `HEAD` or `OPTIONS` (so no CORS preflight support), and no `Content-Type` check.
- Repeated query keys keep only the first value.
- `Decimal` is turned into `float`. For exact money, send strings.
- The whole body is read into memory (limited to 1 MB). No streaming, no multipart.
- `drain_body` gives up for bodies above 10 MB.
- Duplicate request headers overwrite each other in the lowercase dict.

## Express.js comparison

| Idea | Express | This project |
|---|---|---|
| HTTP server | `http.createServer(app)` / `app.listen` | `ThreadingHTTPServer` via `App.run()` |
| Concurrency | single thread + event loop | one thread per request |
| JSON body | `express.json()` middleware | `request.json()` called by the handler |
| Query | `req.query` | `request.query` (first value only) |
| Headers | `req.headers` (lowercase) | `request.headers` (lowercase) |
| Send JSON | `res.status(201).json(obj)` | `return json_response(obj, 201)` |
| Body limit | `express.json({limit: "1mb"})` | `MAX_BODY_SIZE` in `core/server.py` |
| Access log | `morgan` | `access_logger.info(...)` in `process()` |
