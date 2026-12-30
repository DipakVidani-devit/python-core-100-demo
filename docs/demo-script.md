# Demo Script: Building a Backend Framework in Plain Python (60 minutes)

A presenter guide for a one-hour live POC session. Each block has a time box, what to say, what to show, and the commands to run with the output you should see. All outputs below come from a real run of this project.

**Audience:** developers who know some Python and have used a framework like Express, Flask or FastAPI.
**Key message:** a web framework is not magic. It is a loop that reads bytes, finds a function, calls it, and writes bytes back. We built every part of it with the standard library.

---

## Agenda

| Time | Block | Stage doc |
|------|-------|-----------|
| 00:00 - 00:05 | Intro and architecture | [README](../README.md) |
| 00:05 - 00:10 | Start the server (PostgreSQL) | [README](../README.md) |
| 00:10 - 00:17 | Router | [Stage 1](stage-01-router.md) |
| 00:17 - 00:24 | Request and Response | [Stage 2](stage-02-request-response.md) |
| 00:24 - 00:29 | Error handling | [Stage 3](stage-03-error-handling.md) |
| 00:29 - 00:35 | Models and validation | [Stage 4](stage-04-models-validation.md) |
| 00:35 - 00:40 | Services and dependency injection | [Stage 5](stage-05-services.md) |
| 00:40 - 00:50 | PostgreSQL: pool, transactions, safe SQL | [Stage 6](stage-06-postgresql.md) |
| 00:50 - 00:56 | Reports, pagination, logging, health | [Stage 7](stage-07-advanced-features.md) |
| 00:56 - 01:00 | Tests, limitations, Q&A | |

If you run late, shorten Stage 2 and Stage 5 (talk, don't type). Do not cut the PostgreSQL block, it is the most interesting part for most audiences.

---

## Before the session (15 minutes, the day before or earlier)

1. Open the project in VS Code. Keep these files in tabs, in this order:
   `core/router.py`, `core/app.py`, `core/server.py`, `core/request.py`, `core/errors.py`, `app/validators/product_validator.py`, `app/main.py`, `app/repositories/pg_product_repository.py`, `db/schema.sql`.
2. Open **two Git Bash terminals** (the `curl` commands use bash quoting; PowerShell mangles the JSON quotes). Terminal A runs the server, terminal B sends requests.
3. Check the basics:
   ```bash
   python --version                         # 3.12+
   pip install -r requirements.txt
   python -m unittest discover -s tests     # expect: Ran 79 tests ... OK (needs PostgreSQL)
   ```
4. Check `.env` has a working `DATABASE_URL`. The tests wipe the database they use, so set `TEST_DATABASE_URL` to a different, throwaway database. Then reset the demo database to the seed data (it has categories 1-4 and products 1-10):
   ```bash
   python scripts/init_db.py --seed         # WARNING: drops and recreates the tables
   ```
5. Check port 8000 is free. If something else uses it, use `PORT=8001` in every server command and `B=http://127.0.0.1:8001` below.
6. Increase the terminal font size. Close chat apps and notifications.

**Fallback plan:** the app needs PostgreSQL, so check the database connection the day before and again an hour before the session. If it fails on the day, walk through the code (`core/`, validators, services) and show the outputs in this script instead of running them.

---

## 00:00 - 00:05 Intro and architecture

**Say:**
- "Today we open the black box. In Express you write `app.get('/products', handler)` and it just works. We will build that `app.get` ourselves."
- "Rules: Python 3.12 standard library only, plus `psycopg` for PostgreSQL. No Flask, no FastAPI, no Django."
- "The project has two parts. `core/` is the framework and never imports the app. `app/` is a products API built on top of it."

**Show** this flow (from the README):

```
HTTP bytes
   -> core/server.py     RequestHandler reads the socket, builds a Request
   -> core/app.py        App.handle(): router.match() -> handler(request)
   -> app/routes/        handler: validate input, call the service
   -> app/services/      business rules
   -> app/repositories/  SQL queries (psycopg)
   <- Response object    -> server writes status, headers, body back
```

**Say:** "Every stage we built adds one box in this picture. We will walk through them in order."

---

## 00:05 - 00:10 Start the server (PostgreSQL)

**Terminal A:**
```bash
python scripts/init_db.py --seed      # fresh seed data (drops tables!)
python -m app.main
```
Expected log:
```
INFO app.main: Starting on 127.0.0.1:8000
INFO core.app: Listening on http://127.0.0.1:8000
```

**Terminal B:**
```bash
B=http://127.0.0.1:8000
J='Content-Type: application/json'
curl -s $B/health
```
```json
{"status": "ok", "database": {"ok": true, "latency_ms": 0.6}}
```
(The latency number varies.)

**Say:** "`python -m app.main` is our `node index.js`. The data lives in PostgreSQL, and the seed script gave us 4 categories (ids 1-4) and 10 products (ids 1-10) to play with. Health shows the database answered a `SELECT 1`."

---

## 00:10 - 00:17 Stage 1: Router

**Show** `core/router.py`. Point at the line that turns a pattern into a regex:

```python
# "/products/{id}" becomes the regex ^/products/(?P<id>[^/]+)$
regex = re.sub(r"\{(\w+)\}", r"(?P<\1>[^/]+)", pattern)
```

**Say:**
- "A route is just three things: method, pattern, handler function. The router keeps a list of them."
- "To find a route, we loop over the list and try each regex. First match wins. Express does the same thing internally."
- "If the path matches but the method doesn't, that's a 405, not a 404."

**Show** the framework on its own, with no app code and no server:
```bash
python scripts/demo_framework.py
```
```
1) Pattern /hello/{name} becomes regex: ^/hello/(?P<name>[^/]+)$
2) GET /hello/asha?lang=en -> 200 {"hello": "asha", "query": {"lang": "en"}}
3) GET /missing -> 404 {"error": {"code": "not_found", "message": "No route for /missing", "details": null}}
4) GET /boom (traceback below is the server log, the client never sees it):
   -> 500 {"error": {"code": "internal_error", "message": "Internal server error", "details": null}}
```
**Say:** "This proves `core/` is reusable. That script is a whole new mini app in 15 lines." (Keep output 4 for Stage 3.)

**Show** 404 vs 405 over real HTTP:
```bash
curl -s -i $B/nope
```
```
HTTP/1.0 404 Not Found
Content-Type: application/json; charset=utf-8

{"error": {"code": "not_found", "message": "No route for /nope", "details": null}}
```
```bash
curl -s -i -X DELETE $B/health
```
```
HTTP/1.0 405 Method Not Allowed
Allow: GET

{"error": {"code": "method_not_allowed", "message": "Method not allowed", "details": {"allowed": ["GET"]}}}
```

**Show** `core/app.py`, the `get()` / `_decorator()` methods. **Say:** "`@app.get('/products')` just calls `router.add('GET', '/products', handler)`. The decorator is a nicer way to write that."

**Audience question to ask:** "What happens if two routes match the same path?" (Answer: the first one added wins, because we loop in order.)

---

## 00:17 - 00:24 Stage 2: Request and Response

**Show** `core/server.py`, `make_handler()`. **Say:**
- "`http.server` gives us a class with methods `do_GET`, `do_POST`, ... Python calls one of them for every request."
- "All our `do_*` methods call `process()`. It reads the body using `Content-Length`, builds our own `Request` object, calls `app.handle()`, and writes the `Response`."
- "`ThreadingHTTPServer` handles each request in its own thread. Node uses one thread and an event loop instead."

**Show** `core/request.py`. **Say:** "Query strings are parsed with `urllib.parse.parse_qs`. Headers are stored with lowercase keys so `Content-Type` and `content-type` both work. `request.json()` parses the body only when asked, like `express.json()` but lazy."

**Create data** (the seed already holds ids 1-4 and 1-10, so new rows get id 5 and 11):
```bash
curl -s -X POST $B/categories -H "$J" -d '{"name": "Garden", "description": "Outdoor"}'
```
```json
{"id": 5, "name": "Garden", "description": "Outdoor", "created_at": "2026-12-30T10:50:56.254090+05:30"}
```
(Your `created_at` will differ.)
```bash
curl -s -X POST $B/products -H "$J" -d '{"name": "Garden Hose", "price": 19.99, "stock": 50, "category_id": 5}'
```
```json
{"id": 11, "name": "Garden Hose", "description": null, "price": 19.99, "stock": 50, "category_id": 5, "created_at": "...", "updated_at": "..."}
```

**Broken JSON (missing closing brace):**
```bash
curl -s -X POST $B/products -H "$J" -d '{"name": "Mouse", "price": 19.99'
```
```json
{"error": {"code": "bad_request", "message": "Request body is not valid JSON", "details": null}}
```

**Point at terminal A**, the access log line per request:
```
INFO access: POST /products 201 1.4ms      (your timing will differ)
```
**Say:** "We replaced the default `http.server` logging with one clean line per request, like the `morgan` middleware in Express."

---

## 00:24 - 00:29 Stage 3: Error handling

**Show** `core/errors.py`. **Say:** "Every expected error is a subclass of `HTTPError` with a status, a code and a message. Code anywhere can `raise NotFound(...)` and stop the request."

**Show** `App.handle()` in `core/app.py`:
```python
except HTTPError as error:
    return error_response(error.status, error.code, error.message,
                          error.details, error.headers)
except Exception:
    logger.exception("Unhandled error on %s %s", request.method, request.path)
    return error_response(500, "internal_error", "Internal server error")
```

**Say:**
- "This is the only `try/except` that builds error responses. It plays the role of Express's error middleware `(err, req, res, next)`."
- "Known errors become clean JSON. Unknown bugs become a 500. The traceback goes to our log, never to the client, because stack traces leak internals."
- Remind them of output 4 from `demo_framework.py`.

**Key point:** "Every error in this API has the same shape: `{"error": {"code", "message", "details"}}`. A frontend can handle all of them with one function."

---

## 00:29 - 00:35 Stage 4: Models and validation

**Show** a request with everything wrong at once:
```bash
curl -s -X POST $B/products -H "$J" -d '{"name": "", "price": -5, "stock": "many", "colour": "red"}'
```
```json
{"error": {"code": "validation_error", "message": "Validation failed",
  "details": {"colour": "unknown field", "name": "must not be empty", "price": "must be >= 0", "stock": "must be an integer"}}}
```

**Say:** "All errors are reported at once, not one by one. The user fixes the whole form in one go."

**Show** `app/validators/product_validator.py`. **Say:**
- "No library like Pydantic or Joi. Each field check is a plain function that returns an error message or the cleaned value."
- "Money uses `Decimal`, never `float`. `0.1 + 0.2` is not `0.3` in floats."
- "Unknown fields are rejected. This catches typos like `colour` instead of a silently ignored field."

**Business rule error** (comes from the service, not the validator):
```bash
curl -s -X POST $B/products -H "$J" -d '{"name": "Ghost", "price": 1, "category_id": 99}'
```
```json
{"error": {"code": "validation_error", "message": "Validation failed", "details": {"category_id": "category does not exist"}}}
```

**Show** `app/models/product.py` briefly: "A `@dataclass` with `to_dict()`. Like a TypeScript interface plus a serializer."

---

## 00:35 - 00:40 Stage 5: Services and dependency injection

**Show** `app/main.py`, `create_app()`:
```python
pool = create_pool(settings)
category_repo = PgCategoryRepository(pool)
product_repo = PgProductRepository(pool)
report_repo = PgReportRepository(pool)
...
product_service = ProductService(product_repo, category_repo)
```

**Say:**
- "This is dependency injection with no container and no library: we create objects and pass them in. Pool goes into repositories, repositories go into services, services go into routes."
- "`ProductService` never writes `PgProductRepository(...)` itself. It uses whatever object it receives, as long as it has the methods `find_all`, `find_by_id`, `create`, `update`, `delete`. That's duck typing. So a test, or a future change, could hand it a different repository without touching the service. (We don't ship a fake one. Our tests use the real database.)"
- "Layers: routes deal with HTTP, services hold business rules, repositories talk to storage. A route never writes SQL."

**Show** a business rule:
```bash
curl -s -X DELETE $B/categories/5
```
```json
{"error": {"code": "conflict", "message": "Category still has products", "details": {"id": 5, "product_count": 1}}}
```
**Say:** "Category 5 is the Garden category we made earlier. The hose we put in it blocks the delete. The service counts the products and answers 409 with a friendly message. If two requests raced, the database's `ON DELETE RESTRICT` would still stop the delete."


**Stop the server** in terminal A (`Ctrl+C`). We will reset the data before the next block so the numbers match the seed.

---

## 00:40 - 00:50 Stage 6: PostgreSQL

**Show** `db/schema.sql`: `NUMERIC(10,2)` for money, `CHECK (price >= 0)`, the foreign key with `ON DELETE RESTRICT`. **Say:** "The database is the last line of defence. Even if our validator had a bug, PostgreSQL would reject a negative price."

**Terminal A** (reset to the seed data, then start again):
```bash
python scripts/init_db.py --seed      # fresh seed data (drops tables!)
python -m app.main
```

**Terminal B:**
```bash
curl -s $B/health
```
```json
{"status": "ok", "database": {"ok": true, "latency_ms": 0.6}}
```

**Say:** "This is the only storage the app has. Every request goes through a pooled connection and parameterized SQL."

### Connection pool

**Show** `app/db.py`, `create_pool()`. **Say:** "Opening a PostgreSQL connection takes several milliseconds: TCP, authentication, setup. The pool opens a few once and lends them out. Like `new Pool()` in `node-postgres`."

### Filtering and safe SQL

```bash
curl -s "$B/products?category_id=1&min_price=10&sort=price&order=desc"
```
```json
{"data": [{"id": 3, "name": "Mechanical Keyboard", "price": 89.0, ...}, {"id": 1, "name": "Wireless Mouse", "price": 19.99, ...}],
 "pagination": {"page": 1, "per_page": 10, "total": 2, "total_pages": 1}}
```

**Show** `_build_where()` in `app/repositories/pg_product_repository.py`. **Say:**
- "User values never go into the SQL text. We add a `%s` placeholder and put the value in a separate list. psycopg sends them separately to PostgreSQL."
- "Column names can't be placeholders, so `sort` is checked against a fixed dictionary of allowed columns."

**Try a SQL injection live:**
```bash
curl -s -G $B/products --data-urlencode "search=' OR 1=1 --"
```
```json
{"data": [], "pagination": {"page": 1, "per_page": 10, "total": 0, "total_pages": 0}}
```
**Say:** "If we had glued the string into the SQL, this would return every product. Instead PostgreSQL searched for a product literally named `' OR 1=1 --` and found none."

### Transactions

**Show** `create_many()` in `pg_product_repository.py`:
```python
with self.pool.connection() as conn:
    for clean in clean_items:
        conn.execute("INSERT INTO products ...", (...))
```
**Say:** "Everything inside the `with` block is one transaction. If the block ends normally, psycopg commits. If any line raises, it rolls back everything."

**Run the rollback demo:**
```bash
python scripts/demo_rollback.py
```
```
Products before: 10
Insert failed: {'items[1]': {'category_id': 'category does not exist'}}
Products after:  10 (Pen was rolled back)
```
**Say:** "Pen was inserted first, then Ghost failed on the foreign key. PostgreSQL undid Pen too. All or nothing."

**Same through the API:**
```bash
curl -s -X POST $B/products/bulk -H "$J" -d '[{"name": "Pen", "price": 1.5, "category_id": 2}, {"name": "Ghost", "price": 1, "category_id": 99}]'
```
```json
{"error": {"code": "validation_error", "message": "Validation failed", "details": {"items[1]": {"category_id": "category does not exist"}}}}
```
**Say:** "Through the API the service checks categories first, so a bad request never even opens a transaction. Checking early is cheaper. The transaction is the safety net."

---

## 00:50 - 00:56 Stage 7: Reports, pagination, logging, health

**SQL reports:**
```bash
curl -s $B/reports/inventory-by-category
```
```json
{"data": [
  {"category_id": 2, "category_name": "Books", "product_count": 2, "total_stock": 27, "inventory_value": 816.5, "avg_price": 32.2},
  {"category_id": 1, "category_name": "Electronics", "product_count": 3, "total_stock": 65, "inventory_value": 2090.0, "avg_price": 38.83},
  {"category_id": 3, "category_name": "Home", "product_count": 2, "total_stock": 108, "inventory_value": 1117.0, "avg_price": 16.63},
  {"category_id": 4, "category_name": "Toys", "product_count": 2, "total_stock": 5, "inventory_value": 199.95, "avg_price": 27.5}]}
```
```bash
curl -s "$B/reports/low-stock?threshold=5"
curl -s $B/reports/price-summary
```
```json
{"product_count": 10, "min_price": 3.2, "max_price": 89.0, "avg_price": 27.23}
```

**Show** the report SQL in `app/repositories/pg_report_repository.py`. **Say:** "`GROUP BY`, `SUM(price * stock)`, `LEFT JOIN`. The database does the maths over all rows. We don't load every product into Python to add them up."

**Pagination:**
```bash
curl -s "$B/products?per_page=3&page=4"
```
```json
{"data": [{"id": 10, "name": "Notebook", ...}], "pagination": {"page": 4, "per_page": 3, "total": 10, "total_pages": 4}}
```
**Say:** "`LIMIT` and `OFFSET` in SQL, plus a `COUNT(*)` so the client knows how many pages exist. The helpers live in `core/utils.py` so any app can reuse them."

```bash
curl -s "$B/products?page=abc"
```
```json
{"error": {"code": "validation_error", "message": "Invalid parameter", "details": {"page": "must be an integer"}}}
```

**Config and logging:** show `.env` and `core/config.py`. **Say:** "A 40-line `.env` parser (`core/config.py`) instead of `dotenv`. Real environment variables win over the file, which is how production servers configure apps."

**Health check:** "Load balancers and Kubernetes call `/health`. It runs `SELECT 1` and returns 503 `{"status": "error", "database": {"ok": false}}` if the database is down."

---

## 00:56 - 01:00 Tests, limitations, Q&A

**Run** (or show a recording if short on time; time it once beforehand, it needs the database):
```bash
python -m unittest discover -s tests
```
```
Ran 79 tests in 36.7s

OK
```
**Say:** "The tests need a real PostgreSQL. The API tests start the real server on a random port and send real HTTP requests with `urllib`, and the database tests check constraints, `LIKE` escaping, filters, sorting, exact money values, 20 threads writing at once with a pool of 4 connections, and the seed report numbers. If the database is down they fail loudly instead of skipping, so a green run always means the database was tested. The router, request/response, validator and health/config tests need no database."

**Be honest about limitations** (good for trust):
- No HTTPS, no auth, no CORS. HEAD and OPTIONS requests get Python's default HTML error page.
- One thread per request: fine for learning and small internal tools, not for thousands of connections. Production Python uses ASGI servers like uvicorn.
- No middleware system, no migrations tool, no async.

**Closing line:** "Now when you use FastAPI or Express, you know what `app.get`, `req.body`, error middleware and connection pools are doing underneath. That was the goal."

**Likely questions:**

| Question | Short answer |
|----------|--------------|
| Why not async? | `http.server` is thread based. Async would need `asyncio` streams and an async driver. More concepts for beginners. |
| Would you use this in production? | No. Use FastAPI or Flask. This exists to learn how they work. |
| How would you add auth? | Read the `Authorization` header in a helper, raise a 401 `HTTPError` subclass if it is missing or invalid, and call it at the start of each protected handler. |
| How does it compare to Express? | Same ideas: router list, request/response objects, one error handler. Express adds a middleware chain (`next()`). |
| Why `Decimal` but floats in the JSON output? | JSON has no decimal type. Many APIs send money as a string to be exact. We chose numbers for readability and say so in the code. |

---

## After the session

- Reset the demo DB: `python scripts/init_db.py --seed`.
- Share the [README](../README.md) and the 7 stage docs as follow-up reading.
