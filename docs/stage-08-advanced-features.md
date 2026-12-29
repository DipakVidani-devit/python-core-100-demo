# Stage 8: Reports, Pagination, Logging, Health Check and Configuration

## Objective and purpose

The last stage adds the features that make an API usable in practice:

- **pagination** for list endpoints,
- **SQL reports** (JOIN, GROUP BY, aggregates),
- **logging** (access log and error tracebacks),
- a **health check** endpoint,
- **configuration** through environment variables and a `.env` file.

## Concepts introduced

- **Pagination**: `page` and `per_page` in, `{"data": [...], "pagination": {...}}` out.
- **Aggregates**: `COUNT`, `SUM`, `AVG`, `MIN`, `MAX` with `GROUP BY`; `LEFT JOIN` to keep empty groups.
- **Feature availability by storage**: reports exist only with PostgreSQL. JSON mode answers 501.
- **Python `logging`**: loggers by name, one format, a level from config.
- **Health check**: a cheap endpoint that tells a load balancer or a human the service is alive and the database answers.
- **12-factor style config**: real environment variables override the `.env` file.

## Files created or modified

| File | Role |
|---|---|
| `core/utils.py` | `parse_int`, `parse_pagination`, `build_pagination_meta`, `build_list_body` |
| `core/logging_setup.py` | `setup_logging(level_name)` |
| `core/server.py` | access log line in `process()` (stage 2) |
| `core/config.py` | `load_env_file`, `get_env`, `get_int_env`, `get_bool_env` |
| `app/config.py` | `Settings`, `load_settings()` |
| `app/repositories/pg_report_repository.py` | `PgReportRepository` |
| `app/services/report_service.py` | `ReportService` |
| `app/routes/report_routes.py` | `register_report_routes` |
| `app/routes/health_routes.py` | `register_health_routes` |
| `app/db.py` | `check_db(pool)` |
| `.env.example` | documented variables |

## Step-by-step implementation explanation

### Part A: pagination (`core/utils.py`)

`parse_int` turns a string into an int or raises a 422 that names the parameter:

```python
def parse_int(value, name, min_value=None, max_value=None):
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValidationError("Invalid parameter", {name: "must be an integer"})
    if min_value is not None and number < min_value:
        raise ValidationError("Invalid parameter", {name: "must be >= %d" % min_value})
    ...
```

`parse_pagination` uses it with defaults 10 and max 100:

```python
def parse_pagination(query, default_per_page=10, max_per_page=100):
    page = parse_int(query.get("page", 1), "page", 1)
    per_page = parse_int(query.get("per_page", default_per_page), "per_page", 1, max_per_page)
    offset = (page - 1) * per_page
    return page, per_page, offset
```

Page 3 with 10 per page gives `offset = 20`, which is passed to `LIMIT ... OFFSET ...` (PostgreSQL) or to a list slice (JSON).

`build_pagination_meta` rounds the page count up:

```python
total_pages = (total + per_page - 1) // per_page  # round up
return {"page": page, "per_page": per_page, "total": total, "total_pages": total_pages}
```

`build_list_body(items, page, per_page, total)` returns `{"data": items, "pagination": {...}}`. Both `GET /products` and `GET /categories` use it. Asking for a page past the end gives an empty `data` list, not an error. If `total` is 0, `total_pages` is 0.

### Part B: reports

Three SQL queries in `app/repositories/pg_report_repository.py`.

**Inventory by category** uses `LEFT JOIN` so categories with no products still appear (with zeros):

```sql
SELECT c.id AS category_id, c.name AS category_name,
       COUNT(p.id) AS product_count,
       COALESCE(SUM(p.stock), 0) AS total_stock,
       COALESCE(SUM(p.price * p.stock), 0) AS inventory_value,
       COALESCE(ROUND(AVG(p.price), 2), 0) AS avg_price
FROM categories c LEFT JOIN products p ON p.category_id = c.id
GROUP BY c.id, c.name ORDER BY c.name
```

(The real code builds this as concatenated string fragments.) Products without a category are not part of this report (a code comment says so).

**Low stock** takes a threshold as a bound parameter:

```sql
SELECT p.id, p.name, p.stock, p.price, c.name AS category_name
FROM products p LEFT JOIN categories c ON c.id = p.category_id
WHERE p.stock <= %s ORDER BY p.stock ASC, p.id ASC
```

**Price summary** is one row: `COUNT(*)`, `MIN`, `MAX`, `ROUND(AVG(price), 2)`.

`ReportService` raises `NotImplementedYet` when it was built with no repository, which `create_app` does for `STORAGE=json`:

```python
def _repo(self):
    if self.report_repo is None:
        raise NotImplementedYet("Reports need STORAGE=postgres; they are not available with STORAGE=json")
    return self.report_repo
```

Routes (`app/routes/report_routes.py`):

```python
@app.get("/reports/low-stock")
def low_stock(request):
    threshold = parse_int(request.query.get("threshold", 10), "threshold", 0, 1000000)
    return json_response({"threshold": threshold, "data": service.low_stock(threshold)})
```

Report rows are plain dicts from `dict_row`, with `Decimal` values turned into numbers by the JSON encoder.

### Part C: logging

`setup_logging` is called once in `main()`:

```python
def setup_logging(level_name="INFO"):
    level = logging.getLevelName(str(level_name).upper())
    if not isinstance(level, int):
        level = logging.INFO  # unknown name, fall back
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
```

Named loggers in the code: `access` (one line per request, `core/server.py`), `core.app` (startup, and the traceback for unhandled errors), `app.main`, `app.health`. Sample output:

```text
2026-12-29 14:33:49,738 INFO app.main: Starting with STORAGE=json
2026-12-29 14:33:49,738 INFO core.app: Listening on http://127.0.0.1:8765
2026-12-29 14:33:52,806 INFO access: POST /products 201 2.0ms
2026-12-29 14:33:53,378 INFO access: POST /products 400 0.1ms
```

The access log prints only the path (no query string), because it uses `urlsplit(self.path).path`.

### Part D: health check

```python
def register_health_routes(app, storage_name, db_check=None):
    @app.get("/health")
    def health(request):
        body = {"status": "ok", "storage": storage_name}
        if db_check is None:
            return json_response(body)
        try:
            latency_ms = db_check()
        except Exception:
            logger.exception("Database health check failed")
            body["status"] = "error"
            body["database"] = {"ok": False}
            return json_response(body, 503)
        body["database"] = {"ok": True, "latency_ms": latency_ms}
        return json_response(body)
```

`db_check` is a function passed in by `create_app` (it wraps `check_db(pool)`, which runs `SELECT 1` and returns the elapsed milliseconds, with a 3 second connection timeout). It is `None` in JSON mode, so the check does not touch the file system.

### Part E: configuration

`core/config.py` has a tiny `.env` loader:

```python
if key not in os.environ:
    os.environ[key] = value
```

So **real environment variables win** over `.env`. It skips blank lines and `#` comments and strips matching quotes. It does not support multi-line values or `${VAR}` expansion (a `shortcut:` comment).

`get_int_env` raises `ValueError` for a non-integer value. `get_bool_env` is available too (true values: `1`, `true`, `yes`, `on`).

`app/config.py` reads everything into a `Settings` dataclass and validates it:

```python
if settings.storage not in ("json", "postgres"):
    raise ValueError("STORAGE must be 'json' or 'postgres', got %r" % settings.storage)
if settings.storage == "postgres" and not settings.database_url:
    raise ValueError("DATABASE_URL is required when STORAGE=postgres")
```

| Variable | Default | Meaning |
|---|---|---|
| `HOST` | `127.0.0.1` | bind address |
| `PORT` | `8000` | port (integer) |
| `LOG_LEVEL` | `INFO` | Python log level name |
| `STORAGE` | `json` | `json` or `postgres` |
| `JSON_DATA_DIR` | `data` | folder for the JSON files |
| `DATABASE_URL` | empty | required for `postgres` |
| `POOL_MIN` | `1` | minimum pool connections |
| `POOL_MAX` | `10` | maximum pool connections |
| `TEST_DATABASE_URL` | not set | only read by `tests/test_api_postgres.py` |

## How it works internally

Paginated list:

```text
GET /products?page=2&per_page=3&sort=name
        |
validate_list_query(query)  -> parse_pagination -> page=2, per_page=3, offset=3
        |
service.list_products(options) -> repo.find_all(filters, sort, order, limit=3, offset=3)
        |                                   -> (products, total=4)
build_list_body(items, 2, 3, 4)
        |
{"data": [...1 item...], "pagination": {"page": 2, "per_page": 3, "total": 4, "total_pages": 2}}
```

Configuration order: `.env` file < real environment variable. `main()` calls `load_env_file(".env")` first, then `load_settings()`.

## How components communicate

```text
report route -> ReportService -> PgReportRepository -> SQL -> rows (dicts) -> json_response
                     |
                     +-- report_repo is None?  raise NotImplementedYet -> App.handle -> 501

/health route -> db_check() -> check_db(pool) -> SELECT 1 -> latency in ms
                     |
                     +-- raises?  503 {"status": "error", ...}

main() -> load_env_file -> load_settings -> setup_logging -> create_app -> app.run
```

## Practical examples

Paginated list:

```bash
curl.exe -s "http://127.0.0.1:8000/products?sort=name&per_page=3&page=2"
```

```json
{"data": [ ... ], "pagination": {"page": 2, "per_page": 3, "total": 4, "total_pages": 2}}
```

Bad pagination value (422):

```bash
curl.exe -s "http://127.0.0.1:8000/products?per_page=1000"
```

```json
{"error": {"code": "validation_error", "message": "Invalid parameter", "details": {"per_page": "must be <= 100"}}}
```

Health, JSON mode:

```json
{"status": "ok", "storage": "json"}
```

Health, PostgreSQL mode (the latency number varies):

```json
{"status": "ok", "storage": "postgres", "database": {"ok": true, "latency_ms": 1.4}}
```

Health, database down (status code 503):

```json
{"status": "error", "storage": "postgres", "database": {"ok": false}}
```

Reports in PostgreSQL mode. The numbers below come from a live run against the seeded database (what you should see right after `python scripts/init_db.py --seed`; `Decimal` values print as JSON numbers):

```bash
curl.exe -s http://127.0.0.1:8000/reports/inventory-by-category
```

```json
{"data": [
  {"category_id": 2, "category_name": "Books", "product_count": 2, "total_stock": 27, "inventory_value": 816.5, "avg_price": 32.2},
  {"category_id": 1, "category_name": "Electronics", "product_count": 3, "total_stock": 65, "inventory_value": 2090.0, "avg_price": 38.83},
  {"category_id": 3, "category_name": "Home", "product_count": 2, "total_stock": 108, "inventory_value": 1117.0, "avg_price": 16.63},
  {"category_id": 4, "category_name": "Toys", "product_count": 2, "total_stock": 5, "inventory_value": 199.95, "avg_price": 27.5}
]}
```

```bash
curl.exe -s "http://127.0.0.1:8000/reports/low-stock?threshold=5"
```

```json
{"threshold": 5, "data": [
  {"id": 8, "name": "Puzzle 1000", "stock": 0, "price": 15.0, "category_name": "Toys"},
  {"id": 5, "name": "SQL Handbook", "stock": 2, "price": 34.5, "category_name": "Books"},
  {"id": 2, "name": "USB-C Cable", "stock": 3, "price": 7.5, "category_name": "Electronics"},
  {"id": 9, "name": "Building Blocks", "stock": 5, "price": 39.99, "category_name": "Toys"}
]}
```

```bash
curl.exe -s http://127.0.0.1:8000/reports/price-summary
```

```json
{"product_count": 10, "min_price": 3.2, "max_price": 89.0, "avg_price": 27.23}
```

Reports in JSON mode (501):

```json
{"error": {"code": "not_implemented", "message": "Reports need STORAGE=postgres; they are not available with STORAGE=json", "details": null}}
```

## Testing instructions

- Pagination helpers: `tests/test_request_response.py`, class `UtilsTests` (`test_parse_int`, `test_parse_pagination`, `test_pagination_meta`).
- Pagination end to end: `tests/api_cases.py` `test_filters_sort_pagination` and `test_invalid_query_params`.
- Health: `JsonApiTests.test_health_shows_json_storage`, `PostgresApiTests.test_health_shows_postgres`.
- Reports in JSON mode: `JsonApiTests.test_reports_are_501`.
- Reports in PostgreSQL: `PostgresApiTests.test_reports` (checks the LEFT JOIN keeps an empty category, low-stock ordering, 422 on `threshold=abc`, and the price summary).

```bash
python -m unittest tests.test_request_response.UtilsTests -v
python -m unittest tests.test_api_json -v
python -m unittest tests.test_api_postgres -v
```

The PostgreSQL tests drop and recreate tables. Read the warning in stage 7.

## Limitations and possible improvements

- Offset pagination only. There is no cursor or `Link` header.
- Reports are not cached, filtered by date, or paginated.
- Reports are unavailable in JSON mode. Implementing them in Python would be possible, but the point of the stage is to show SQL.
- `/health` runs a database query on every call. There is no split between "liveness" and "readiness" checks.
- Logging is plain text to stderr via `basicConfig`. There is no JSON format, no request ID, no log file rotation.
- The `.env` parser is minimal (see `shortcut:` in `core/config.py`). `python-dotenv` handles more cases.
- `get_bool_env` is exported but no setting currently uses it.

## Express.js comparison

| Idea | Express | This project |
|---|---|---|
| Pagination | hand-written, or a plugin | `parse_pagination` + `build_list_body` |
| Access log | `morgan("tiny")` | `access` logger in `core/server.py` |
| App logger | `winston` / `pino` | stdlib `logging` |
| Env loading | `dotenv` (`dotenv.config()`) | `load_env_file` |
| Config object | `process.env` everywhere or a config module | `Settings` dataclass |
| Health check | `app.get("/health", ...)` | same idea, with a DB ping |
| Reports | SQL through `pg` or an ORM query builder | raw SQL in `PgReportRepository` |
