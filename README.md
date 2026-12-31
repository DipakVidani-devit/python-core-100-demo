# Plain-Python REST Framework + Products API

A small REST framework built from the Python standard library (`http.server`), and a products + categories API built on top of it. The goal is to learn **how a backend framework works inside**: routing, request and response objects, error handling, validation, service layers, and storage in PostgreSQL.

If you know Express.js, every stage has a comparison section.

## Architecture

The project has two parts:

- `core/` is the framework. It knows nothing about products and never imports `app`.
- `app/` is the application built with that framework.

```text
 Client (curl, browser, tests)
        |  HTTP
        v
 core/server.py   ThreadingHTTPServer, one thread per request, body limit, access log
        |  Request
        v
 core/app.py      App.handle(): the single try/except for the whole API
        |
        v
 core/router.py   match (method, path) -> handler + path params   (404 / 405)
        |
        v
 app/routes/*     parse request, validate input         --> app/validators/*  (422)
        |
        v
 app/services/*   business rules                        (404 / 409 / 422)
        |
        v
 app/repositories/*   SQL queries (psycopg)          (built once in app/main.py)
        |
        v
 PostgreSQL (connection pool)
```

### Request lifecycle

1. The server thread reads the HTTP request and builds a `Request` (or answers 400/413 on a bad `Content-Length` or oversized body).
2. `App.handle(request)` asks the router for a handler and fills `request.params`.
3. The route handler reads `request.json()` / `request.query`, and runs a validator, which returns a clean dict or raises `ValidationError`.
4. The service applies the business rules and calls a repository.
5. The repository reads or writes data and returns `Product` / `Category` objects.
6. The route returns `json_response(obj.to_dict(), status)`.
7. If anything raises an `HTTPError`, `App.handle` turns it into `{"error": {...}}`. Any other exception becomes a logged 500 with a generic message.
8. The server writes the response and logs one access line: `POST /products 201 2.0ms`.

## Project structure

```text
core/                        framework (no imports from app/)
  __init__.py                re-exports App, Request, Response, errors, helpers
  app.py                     App: get/post/put/patch/delete decorators, handle(), run()
  router.py                  Route, Router: pattern -> regex, 404 / 405
  request.py                 Request: query, headers, body, params, json()
  response.py                Response, json_response, error_response, AppJSONEncoder
  errors.py                  HTTPError and subclasses
  server.py                  make_handler, make_server, body limit, access log
  config.py                  load_env_file, get_env, get_int_env, get_bool_env
  logging_setup.py           setup_logging
  utils.py                   parse_int, parse_pagination, build_pagination_meta, build_list_body
app/
  main.py                    entry point and wiring: create_app(settings)
  config.py                  Settings dataclass, load_settings()
  db.py                      create_pool, check_db
  models/                    Product, Category dataclasses
  validators/                product_validator, category_validator
  repositories/              pg_product_repository, pg_category_repository, pg_report_repository
  services/                  ProductService, CategoryService, ReportService
  routes/                    product, category, report, health routes
db/
  schema.sql                 tables (DROPS existing ones first)
  seed.sql                   sample data
scripts/
  init_db.py                 creates tables, optional --seed
tests/                       unittest suites (see "Running the tests")
docs/                        7 stage documents + demo script
postman/                     Postman collection (import and run)
.env.example                 sample configuration
requirements.txt             psycopg[binary], psycopg-pool
```

## Installation

You need Python 3.12 or newer.

```powershell
python -m pip install --user -r requirements.txt
```

No virtual environment is needed. Everything except the PostgreSQL driver (`psycopg` and `psycopg-pool`) comes from the Python standard library. `--user` installs the two packages for your user account only, so no admin rights are needed. A virtual environment is still fine if you prefer to keep packages per project.

You also need a running PostgreSQL server (see "Database setup" below). The app does not start without one.

Copy the sample configuration:

```powershell
copy .env.example .env
```

## Environment configuration

`.env` is read by `core.config.load_env_file`. Real environment variables take priority over `.env`.

| Variable              | Default       | Description                                                                                                                                                                                                        |
| --------------------- | ------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `HOST`              | `127.0.0.1` | Address to listen on.                                                                                                                                                                                              |
| `PORT`              | `8000`      | Port to listen on (integer).                                                                                                                                                                                       |
| `LOG_LEVEL`         | `INFO`      | `DEBUG`, `INFO`, `WARNING`, `ERROR`. Unknown names fall back to `INFO`.                                                                                                                                  |
| `DATABASE_URL`      | empty         | **Required.** Startup fails with `DATABASE_URL is required` if it is empty. Example: `postgresql://USER:PASSWORD@localhost:5432/rest_api`. Also used by `scripts/init_db.py` and the PostgreSQL tests. |
| `POOL_MIN`          | `1`         | Minimum connections in the pool.                                                                                                                                                                                   |
| `POOL_MAX`          | `10`        | Maximum connections in the pool.                                                                                                                                                                                   |
| `TEST_DATABASE_URL` | not set       | Optional separate database for the PostgreSQL tests. Falls back to `DATABASE_URL`.                                                                                                                               |

## Database setup

1. Install PostgreSQL and create an empty database. In pgAdmin, right-click Databases, then Create. Or with psql:

   ```sql
   CREATE DATABASE rest_api;
   ```

   `psql` may not be on your PATH on Windows. Call it with the full path, for example:

   ```powershell
   & "C:\Program Files\PostgreSQL\18\bin\psql.exe" -U postgres -c "CREATE DATABASE rest_api;"
   ```
2. Put the connection string in `.env`:

   ```text
   DATABASE_URL=postgresql://postgres:YOUR_PASSWORD@localhost:5432/rest_api
   ```
3. Create the tables and load sample data:

   ```powershell
   python scripts/init_db.py --seed
   ```

   Warning: `db/schema.sql` begins with `DROP TABLE`, so this script deletes existing `products` and `categories` data. Leave out `--seed` to create empty tables. `psql` is not needed because the script runs the SQL with psycopg.

## Running the server

```powershell
python scripts/init_db.py --seed   # first time only (drops and recreates the tables)
python -m app.main
```

`DATABASE_URL` comes from `.env` or from the environment. The server logs `Starting on 127.0.0.1:8000` and then `Listening on http://127.0.0.1:8000`. Try it:

```powershell
curl.exe -s http://127.0.0.1:8000/health
```

On Windows PowerShell, use `curl.exe`, because plain `curl` is an alias for `Invoke-WebRequest`. For JSON bodies, writing the JSON into a file and using `-d "@file.json"` avoids quoting problems.

## Running the tests

```powershell
python -m unittest discover -s tests -v
```

Run one file or class:

```powershell
python -m unittest tests.test_router -v
python -m unittest tests.test_api.ApiTests -v
```

There are 79 tests. Four files need no database:

- `test_router.py`, `test_request_response.py`, `test_validators.py`, `test_health_config.py`: unit tests (routing, request/response objects, validators, health 503 with a failing check, missing `DATABASE_URL`).

Two files need PostgreSQL. They start the real server on a free port and talk to it over HTTP:

- `test_api.py` (`ApiTests`): HTTP behaviour. CRUD, validation (422), 404/405/400/413, bulk create, filters, sort, pagination.
- `test_postgres.py` (`PostgresTests`, `SeedDataTests`): database-specific checks. Database constraints (negative price/stock, `ON DELETE RESTRICT`), duplicate names at repository level, `LIKE` wildcard escaping (`%` and `_`), every filter, every sort column in both directions, a page past the end, exact money values, bulk rollback, SQL injection text, 20 threads creating products at once with a pool of 4 connections, and the seed-data report numbers.

Both DB files share the base class `PostgresTestCase` in `tests/helpers.py`.

**The database tests do not skip.** If PostgreSQL is not reachable, they fail in `setUpClass` with `RuntimeError: PostgreSQL not reachable. Set TEST_DATABASE_URL (or DATABASE_URL) in .env to a test database that may be wiped.` A green run therefore always means the database was really tested.

**Warning:** the PostgreSQL tests run `db/schema.sql` before every test, which **drops and recreates** `products` and `categories`. Point `TEST_DATABASE_URL` at a throwaway database. If it is not set, the tests use `DATABASE_URL` and will wipe that database.

### Postman collection

Import `postman/python-core-api.postman_collection.json` in Postman (File > Import). Start the server, set the `baseUrl` collection variable if you don't use `http://127.0.0.1:8000`, then run the whole collection with the Collection Runner. It creates its own category and products, checks every endpoint (CRUD, filters, bulk, errors, reports), and deletes what it created, so you can run it again.

Command line, with Node.js installed:

```bash
npx newman run postman/python-core-api.postman_collection.json --env-var baseUrl=http://127.0.0.1:8000
```

## API reference

Base URL: `http://127.0.0.1:8000`. Request and response bodies are JSON.

### Endpoints

| Method | Path                               | Query params                                                                                                                                                                                                    | Description                                                                                                                | Status codes                                      |
| ------ | ---------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------- |
| GET    | `/health`                        | none                                                                                                                                                                                                            | Service status and database latency.                                                                                       | 200, 503 (database down)                          |
| GET    | `/categories`                    | `page`, `per_page`                                                                                                                                                                                          | Paginated list of categories, ordered by id.                                                                               | 200, 422                                          |
| POST   | `/categories`                    | none                                                                                                                                                                                                            | Create a category. Body: `name` (required), `description`.                                                             | 201, 400, 409 (name exists), 422                  |
| GET    | `/categories/{id}`               | none                                                                                                                                                                                                            | One category.                                                                                                              | 200, 404, 422 (bad id)                            |
| PUT    | `/categories/{id}`               | none                                                                                                                                                                                                            | Replace a category (same rules as create).                                                                                 | 200, 400, 404, 409, 422                           |
| DELETE | `/categories/{id}`               | none                                                                                                                                                                                                            | Delete a category. Fails if it still has products.                                                                         | 200 `{"success": true, "data": {"deleted": true, "id": N}}`, 404, 409, 422 |
| GET    | `/products`                      | `category_id`, `min_price`, `max_price`, `in_stock` (`true`/`false`/`1`/`0`), `search`, `sort` (`name`, `price`, `created_at`), `order` (`asc`, `desc`), `page`, `per_page` | Filtered, sorted, paginated products. Defaults: `sort=created_at`, `order=asc`, `page=1`, `per_page=10` (max 100). | 200, 422                                          |
| POST   | `/products`                      | none                                                                                                                                                                                                            | Create a product. Body: `name`, `price` (required), `description`, `stock` (default 0), `category_id`.           | 201, 400, 422                                     |
| POST   | `/products/bulk`                 | none                                                                                                                                                                                                            | Create 1 to 100 products from a JSON array, all or nothing.                                                                | 201 `{"success": true, "data": [...], "count": N}`, 400, 422     |
| GET    | `/products/{id}`                 | none                                                                                                                                                                                                            | One product.                                                                                                               | 200, 404, 422                                     |
| PUT    | `/products/{id}`                 | none                                                                                                                                                                                                            | Replace a product. Omitted optional fields go back to defaults.                                                            | 200, 400, 404, 422                                |
| PATCH  | `/products/{id}`                 | none                                                                                                                                                                                                            | Update only the fields sent (at least one).                                                                                | 200, 400, 404, 422                                |
| DELETE | `/products/{id}`                 | none                                                                                                                                                                                                            | Delete a product.                                                                                                          | 200 `{"success": true, "data": {"deleted": true, "id": N}}`, 404, 422      |
| GET    | `/reports/inventory-by-category` | none                                                                                                                                                                                                            | Per category: product count, total stock, inventory value, average price.                                                  | 200                                               |
| GET    | `/reports/low-stock`             | `threshold` (default 10, 0 to 1000000)                                                                                                                                                                        | Products with `stock <= threshold`, lowest first.                                                                        | 200, 422                                          |
| GET    | `/reports/price-summary`         | none                                                                                                                                                                                                            | Count, min, max and average price.                                                                                         | 200                                               |

Other behavior from the framework:

- A path that exists with another method answers **405** with an `Allow` header.
- An unknown path answers **404**.
- A body over 1 MB answers **413**.
- A trailing slash is ignored (`/products/` works like `/products`).
- HEAD and OPTIONS are not supported.

### Product object

```json
{"id": 1, "name": "Pen", "description": null, "price": 1.5, "stock": 5, "category_id": 1,
 "created_at": "2026-12-29T09:03:52.802155+00:00", "updated_at": "2026-12-29T09:03:52.802155+00:00"}
```

Prices are accepted as numbers or strings with at most 2 decimals, and are returned as JSON numbers.

### Category object

```json
{"id": 1, "name": "Books", "description": "Printed books", "created_at": "2026-12-29T09:03:52.729382+00:00"}
```

### Error response shape

Every error has this shape. `details` is `null` when there is nothing to add.

```json
{"error": {"code": "validation_error", "message": "Validation failed",
           "details": {"name": "is required", "price": "must be >= 0"}}}
```

| Status | `code`               | When                                                                                              |
| ------ | ---------------------- | ------------------------------------------------------------------------------------------------- |
| 400    | `bad_request`        | Empty or invalid JSON body, invalid `Content-Length`                                            |
| 404    | `not_found`          | Unknown path, or the record does not exist                                                        |
| 405    | `method_not_allowed` | Path exists, method does not. Includes `Allow` header                                           |
| 409    | `conflict`           | Duplicate category name, category still has products                                              |
| 413    | `payload_too_large`  | Body over 1 MB                                                                                    |
| 422    | `validation_error`   | Invalid field, id, query parameter, or unknown category                                           |
| 500    | `internal_error`     | Unexpected bug (details only in the server log)                                                   |
| 503    | none (health body)     | `GET /health` when the database check fails: `{"status": "error", "database": {"ok": false}}` |

### Pagination response shape

`GET /products` and `GET /categories`:

```json
{"success": true, "data": [ ... ],
 "pagination": {"page": 2, "per_page": 3, "total": 4, "total_pages": 2}}
```

`POST /products/bulk` returns `{"success": true, "data": [...], "count": N}` (no pagination block).

Every other success response is `{"success": true, "message": "...", "data": <object>}`, for example `{"success": true, "data": {"deleted": true, "id": N}}`. Errors are `{"success": false, "message": "...", "error": {"code": "NOT_FOUND", "details": [{"field": "name", "message": "..."}]}}` (`details` only when present). `/health` is unchanged.

### Quick tour

```powershell
curl.exe -s http://127.0.0.1:8000/health
curl.exe -s "http://127.0.0.1:8000/products?sort=price&order=desc&per_page=5"
curl.exe -s -i -X DELETE http://127.0.0.1:8000/products
```

## Learning path (stage documents)

| Stage | Topic                                        | Document                                                                |
| ----- | -------------------------------------------- | ----------------------------------------------------------------------- |
| 1     | Router and App                               | [docs/stage-01-router.md](docs/stage-01-router.md)                       |
| 2     | Request, Response, HTTP server               | [docs/stage-02-request-response.md](docs/stage-02-request-response.md)   |
| 3     | Error handling                               | [docs/stage-03-error-handling.md](docs/stage-03-error-handling.md)       |
| 4     | Models and validation                        | [docs/stage-04-models-validation.md](docs/stage-04-models-validation.md) |
| 5     | Services and dependency injection            | [docs/stage-05-services.md](docs/stage-05-services.md)                   |
| 6     | PostgreSQL                                   | [docs/stage-06-postgresql.md](docs/stage-06-postgresql.md)               |
| 7     | Reports, pagination, logging, health, config | [docs/stage-07-advanced-features.md](docs/stage-07-advanced-features.md) |

Presenting this project? Use the 60-minute [demo script](docs/demo-script.md) (helpers: `scripts/demo_framework.py`, `scripts/demo_rollback.py`).

## Known limits

This is a teaching project. It uses a threaded standard-library server (no HTTP keep-alive, HTTP/1.0), and has no authentication. Each stage document ends with a list of limitations and ideas for improvement.
