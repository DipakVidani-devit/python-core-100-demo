# Stage 5: Services and Dependency Injection

## Objective and purpose

Route handlers should not contain business rules, and business rules should not contain SQL. This stage adds a **service layer** between routes and storage, and shows how `app/main.py` connects all the parts by hand (**dependency injection**: a class is handed what it needs instead of building it).

## Concepts introduced

- **Layers**: route (HTTP) -> service (rules) -> repository (storage).
- **Business rules**: "a product's category must exist", "you cannot delete a category that still has products".
- **Dependency injection (DI)**: a class receives the things it depends on through its constructor instead of creating them itself.
- **Duck typing**: a service only calls methods by name (`find_by_id`, `create`, ...) on the repository it receives. It does not care which class it is, and no base class is needed.
- **Composition root**: one place (`create_app` in `app/main.py`) that builds and wires everything.

## Files created or modified

| File | Role |
|---|---|
| `app/services/category_service.py` | `CategoryService` |
| `app/services/product_service.py` | `ProductService` |
| `app/services/report_service.py` | `ReportService` (used more in stage 7) |
| `app/routes/category_routes.py`, `product_routes.py`, `report_routes.py`, `health_routes.py` | `register_*_routes(app, service)` functions |
| `app/main.py` | `create_app(settings)` and `main()` wire everything |
| `app/config.py` | `Settings` dataclass and `load_settings()` |

## Step-by-step implementation explanation

### Step 1: a service takes its repositories in the constructor

```python
class CategoryService:
    def __init__(self, category_repo, product_repo):
        # Repositories are passed in (dependency injection), so this class does not
        # know how data is stored.
        self.category_repo = category_repo
        self.product_repo = product_repo
```

`CategoryService` needs the product repository too, because it must count products before a category is deleted.

Why bother? The service never writes `PgCategoryRepository(...)` itself. It just uses whatever object it was given. In production that is the PostgreSQL repository. A test, or a future change (another database, a cache), could pass a different repository object with the same method names, and the service code would not change. (This project does not ship such a fake repository. Its tests run against the real database.)

### Step 2: business rules live in services

Category delete (`CategoryService.delete_category`):

```python
self.get_category(category_id)  # 404 if missing
product_count = self.product_repo.count_by_category(category_id)
if product_count > 0:
    raise Conflict("Category still has products",
                   {"id": category_id, "product_count": product_count})
self.category_repo.delete(category_id)
```

Product create checks the category first (`ProductService._check_category`):

```python
if self.category_repo.find_by_id(category_id) is None:
    raise ValidationError("Validation failed", {"category_id": "category does not exist"})
```

Other rules:

- `get_product`, `update_product`, `delete_product` raise `NotFound("Product %d not found")` when the repository returns `None` or `False`.
- `update_product` is used for both PUT and PATCH. It only checks the category when `category_id` is present and not `None`.
- `create_products_bulk` checks every item's category first (caching lookups in `known_categories`), collects errors as `items[N]`, and only then calls `product_repo.create_many(clean_items)`.

Services raise errors from stage 3. They never build responses.

### Step 3: routes are thin

Every route handler does three things: parse the request, call the service, build the response.

```python
@app.post("/products")
def create_product(request):
    clean = product_validator.validate_create(request.json())
    product = service.create_product(clean)
    return json_response(product.to_dict(), 201)
```

Routes are registered by a function that receives the service:

```python
def register_product_routes(app, service):
    @app.get("/products")
    def list_products(request):
        ...
```

The handlers are closures: they can use `service` because they are defined inside `register_product_routes`. This is how a handler "gets" its service without a global variable.

### Step 4: wiring in `create_app`

```python
def create_app(settings):
    pool = create_pool(settings)
    category_repo = PgCategoryRepository(pool)
    product_repo = PgProductRepository(pool)
    report_repo = PgReportRepository(pool)

    def db_check():
        return check_db(pool)

    category_service = CategoryService(category_repo, product_repo)
    product_service = ProductService(product_repo, category_repo)
    report_service = ReportService(report_repo)

    app = App()
    register_health_routes(app, db_check)
    register_category_routes(app, category_service)
    register_product_routes(app, product_service)
    register_report_routes(app, report_service)

    def cleanup():
        pool.close()

    return app, cleanup
```

Read it top to bottom: create the connection pool, give it to the repositories, give the repositories to the services, give the services to the routes. This is the **only** place that knows the concrete repository classes. Everything below it works with "a repository". `create_app` returns `(app, cleanup)`, and `main()` calls `cleanup()` in a `finally` to close the pool. The tests also call `create_app(Settings(...))` directly.

### Step 5: settings

`app/config.py` has the `Settings` dataclass and `load_settings()`. It reads environment variables and raises `ValueError("DATABASE_URL is required")` when `DATABASE_URL` is empty. See stage 7 for the full variable list.

### Step 6: entry point

```python
def main():
    load_env_file(".env")
    settings = load_settings()
    setup_logging(settings.log_level)
    logging.getLogger("app.main").info("Starting on %s:%d", settings.host, settings.port)
    app, cleanup = create_app(settings)
    try:
        app.run(settings.host, settings.port)
    finally:
        cleanup()
```

## How it works internally

```text
              create_app(settings)
                     |
                     v
          pool = create_pool(settings)
          Pg*Repository(pool)
                     |
                     v
   CategoryService(category_repo, product_repo)
   ProductService(product_repo, category_repo)
   ReportService(report_repo)
                     |
                     v
   register_*_routes(app, service)   -> app.router.routes filled
                     |
                     v
                (app, cleanup)
```

A repository must provide these methods, which the `Pg*` classes have:

- Products: `find_all`, `find_by_id`, `create`, `create_many`, `update`, `delete`, `count_by_category`
- Categories: `find_all`, `find_by_id`, `create`, `update`, `delete`

## How components communicate

```text
HTTP request
   |
   v
route handler  --clean dict-->  Service  --calls-->  Repository (Pg*)
   ^                               |                       |
   |                               |  raises NotFound /    |  returns Product / Category
   |                               |  Conflict / 422       |  objects, or None
   +---- json_response <-- .to_dict()
```

- Routes know: validators, services, `json_response`.
- Services know: `core.errors`, repositories (by method name only).
- Repositories know: models, SQL, and `core.errors` for DB conflicts.

## Practical examples

Create a product in a category that does not exist:

```bash
curl.exe -s -X POST http://127.0.0.1:8000/products -H "Content-Type: application/json" -d "@x.json"
```

with `x.json` = `{"name": "X", "price": 1, "category_id": 999}`:

```json
{"error": {"code": "validation_error", "message": "Validation failed", "details": {"category_id": "category does not exist"}}}
```

Delete a category that still has products (409):

```json
{"error": {"code": "conflict", "message": "Category still has products", "details": {"id": 1, "product_count": 1}}}
```

Delete a product:

```bash
curl.exe -s -X DELETE http://127.0.0.1:8000/products/1
```

```json
{"deleted": true, "id": 1}
```

## Testing instructions

The service rules are exercised through the full API tests in `tests/test_api.py` (class `ApiTests`). They start the real server, so they need PostgreSQL (see stage 6) and fail with a clear message if it is not reachable. Relevant tests:

- `test_delete_category_with_products_is_409`
- `test_product_unknown_category_422`
- `test_bulk_is_all_or_nothing`
- `test_category_duplicate_name_is_409`

```bash
python -m unittest tests.test_api -v
```

## Limitations and possible improvements

- Wiring is manual and long. A DI container is overkill here, but the function grows as services are added.
- No formal interface. If a repository misses a method you find out at runtime (an `AttributeError`, which becomes a 500). `typing.Protocol` would document the contract.
- Check-then-act races: `CategoryService.delete_category` checks the product count and then deletes. Another request could add a product between the two steps. The database protects itself with `ON DELETE RESTRICT`, and the repository turns that error into the same 409 (stage 6).
- Services have no transaction concept. Atomicity is hidden inside `create_many`.
- `register_*_routes` returns nothing. Routes cannot be listed or documented automatically.

## Express.js comparison

| Idea | Express | This project |
|---|---|---|
| Layers | routes -> controllers -> services -> repositories (convention) | route handlers -> services -> repositories |
| DI | usually `require` of singletons, or `awilix` / NestJS DI | constructor arguments, wired in `create_app` |
| Swapping the data layer | swap a module, mock in tests | pass a different repository object |
| Route registration | `router = express.Router(); module.exports = (service) => router` | `register_x_routes(app, service)` |
| Composition root | `app.js` / `index.js` | `create_app` in `app/main.py` |
