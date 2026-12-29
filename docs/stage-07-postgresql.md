# Stage 7: PostgreSQL

## Objective and purpose

Replace the JSON files with a real database. A database gives you transactions, constraints, indexes, and concurrent access from many processes. Thanks to the repository pattern (stage 5), only the repository classes and the wiring change. Services and routes stay the same.

Enable it with `STORAGE=postgres`. Packages: `psycopg[binary]` (the driver, "psycopg 3") and `psycopg-pool` (see `requirements.txt`).

## Concepts introduced

- **Connection pool**: a few long-lived connections that requests borrow, instead of opening a new connection per request.
- **Transaction**: a group of statements that either all succeed or all are undone.
- **Parameterized SQL**: values are sent separately from the SQL text, which prevents SQL injection.
- **Constraints**: `UNIQUE`, `CHECK`, `FOREIGN KEY ... ON DELETE RESTRICT`, enforced by the database.
- **Mapping DB errors to HTTP errors**: unique violation to 409, foreign key violation to 409 or 422.
- **Schema and seed scripts.**

## Files created or modified

| File | Role |
|---|---|
| `app/db.py` | `create_pool(settings)`, `check_db(pool)` |
| `app/repositories/pg_category_repository.py` | `PgCategoryRepository` |
| `app/repositories/pg_product_repository.py` | `PgProductRepository`, `_build_where`, `_escape_like` |
| `app/repositories/pg_report_repository.py` | `PgReportRepository` (stage 8) |
| `db/schema.sql` | tables, constraints, index |
| `db/seed.sql` | sample data |
| `scripts/init_db.py` | `init_database(database_url, seed=False)` runs the SQL files |
| `app/main.py` | chooses the PG repositories when `STORAGE=postgres` |
| `tests/test_api_postgres.py` | `PostgresApiTests` |

## Step-by-step implementation explanation

### Step 1: the schema (`db/schema.sql`)

```sql
CREATE TABLE categories (
    id          SERIAL PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE,
    description TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE products (
    id          SERIAL PRIMARY KEY,
    name        TEXT NOT NULL,
    description TEXT,
    price       NUMERIC(10, 2) NOT NULL CHECK (price >= 0),
    stock       INT NOT NULL DEFAULT 0 CHECK (stock >= 0),
    category_id INT REFERENCES categories (id) ON DELETE RESTRICT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_products_category_id ON products (category_id);
```

The file starts with `DROP TABLE IF EXISTS products; DROP TABLE IF EXISTS categories;`, so running it **deletes all data**.

The validators from stage 4 mirror these constraints (`MAX_PRICE`, `MAX_STOCK`), so most bad input is rejected before reaching the database. The constraints are the last line of defense.

`db/seed.sql` inserts 4 categories (Electronics, Books, Home, Toys) and 10 products. One product (`Notebook`) has `category_id` `NULL`.

### Step 2: the init script

```python
def init_database(database_url, seed=False):
    """Run schema.sql (and seed.sql if seed=True) in one transaction."""
    with psycopg.connect(database_url) as conn:  # commits on success, rolls back on error
        conn.execute(_read_sql("schema.sql"))
        if seed:
            conn.execute(_read_sql("seed.sql"))
```

`psql` is not required. `main()` loads `.env`, reads `DATABASE_URL`, and exits with a message if it is missing. Run it as `python scripts/init_db.py --seed`. The script inserts the project root into `sys.path` so `import core` works from any folder.

### Step 3: the pool (`app/db.py`)

```python
def create_pool(settings):
    pool = ConnectionPool(
        settings.database_url,
        min_size=settings.pool_min,
        max_size=settings.pool_max,
        kwargs={"row_factory": dict_row},  # rows come back as dicts, not tuples
        open=True,
    )
    try:
        pool.wait(timeout=10)  # fail fast if the database is unreachable
    except Exception:
        pool.close()
        raise
    return pool
```

- `min_size` / `max_size` come from `POOL_MIN` / `POOL_MAX`.
- `dict_row` makes every row a dict like `{"id": 1, "name": "Pen"}`. That is what `Product.from_dict` expects.
- If the database cannot be reached within 10 seconds, startup fails with an error instead of starting a server that cannot work.

### Step 4: transactions with `with pool.connection()`

From the docstring in `app/db.py`:

```python
with pool.connection() as conn:
    conn.execute("SELECT ...", (value,))
```

Leaving the `with` block normally **commits**. An exception inside the block **rolls back**, and the connection returns to the pool.

### Step 5: parameterized SQL

Values never go into the SQL string. They go in a separate tuple or list, bound to `%s` placeholders:

```python
conn.execute(
    "SELECT " + COLUMNS + " FROM categories WHERE id = %s", (category_id,)
).fetchone()
```

`COLUMNS` is a constant defined in the file, not user input. The dynamic parts of product queries follow strict rules (from the module docstring):

- values always go through `%s` placeholders,
- the `WHERE` clause is built by joining **fixed** text fragments,
- sort column and direction come from whitelist dicts (`SORT_COLUMNS`, `SORT_ORDERS`).

`_build_where(filters)` returns SQL text and a params list:

```python
if "min_price" in filters:
    parts.append("price >= %s")
    params.append(filters["min_price"])
...
return " WHERE " + " AND ".join(parts), params
```

For `search`, it uses `ILIKE` and escapes `%` and `_` with `_escape_like`, so a search for `50%` matches the literal text.

`find_all` runs two queries on one connection: `COUNT(*)` with the same `WHERE`, then the page of rows:

```python
"SELECT " + COLUMNS + " FROM products" + where_sql
+ " ORDER BY " + order_sql + ", id ASC LIMIT %s OFFSET %s",
params + [limit, offset],
```

The extra `id ASC` makes ordering stable when the sort column has ties.

### Step 6: dynamic UPDATE

`PgProductRepository.update` only sets the columns present in `clean` (so the same method serves PUT and PATCH), from the fixed `UPDATE_COLUMNS` tuple, and always sets `updated_at = now()`:

```python
for column in UPDATE_COLUMNS:
    if column in clean:
        set_parts.append(column + " = %s")
        params.append(clean[column])
set_parts.append("updated_at = now()")
```

`RETURNING` gives back the new row in the same statement. If no row matched, `fetchone()` is `None`, and the repository returns `None` (the service turns this into 404).

### Step 7: database errors become HTTP errors

```python
except psycopg.errors.UniqueViolation:
    raise Conflict("Category name already exists", {"name": clean["name"]})
```

- Duplicate category name: `UniqueViolation` -> 409.
- Deleting a category that has products: `ForeignKeyViolation` (from `ON DELETE RESTRICT`) -> 409 `Category still has products`.
- Product insert/update with an unknown `category_id`: `ForeignKeyViolation` -> 422 via `_bad_category()`.

### Step 8: bulk create is all-or-nothing

```python
created = []
index = 0
with self.pool.connection() as conn:
    for clean in clean_items:
        try:
            row = conn.execute(
                "INSERT INTO products (name, description, price, stock, category_id) "
                "VALUES (%s, %s, %s, %s, %s) RETURNING " + COLUMNS,
                (...),
            ).fetchone()
        except psycopg.errors.ForeignKeyViolation:
            if len(clean_items) == 1:
                raise _bad_category()
            raise _bad_category(index)
        created.append(Product.from_dict(row))
        index += 1
return created
```

All inserts share one connection and one `with` block, which is one transaction. If item 3 fails, the exception leaves the block, psycopg rolls back, and items 1 and 2 disappear. The error names the item: `{"items[2]": {"category_id": "category does not exist"}}`.

## How it works internally

```text
request thread A ----+
request thread B ----+--> pool.connection()  --borrows-->  [conn1][conn2]...[connN]   (min_size..max_size)
request thread C ----+          |
                                v
                       BEGIN (implicit)
                       INSERT ... ; INSERT ... ; INSERT ...
                                |
                 +--------------+---------------+
                 | block ends OK                | exception raised
                 v                              v
              COMMIT                         ROLLBACK
                 |                              |
                 +----- connection returns to the pool -----+
```

If all connections are busy, a thread waits until one is free (default pool timeout applies).

## How components communicate

```text
Service --> PgProductRepository --SQL + params--> ConnectionPool --> PostgreSQL
                  ^                                                     |
                  |<------------- rows as dicts (dict_row) -------------+
                  |
          Product.from_dict(row)
                  |
          (or raises Conflict / ValidationError from DB errors)
```

`create_app` builds the pool once and passes the same pool object to all three Pg repositories. `cleanup()` closes it at shutdown.

## Practical examples

Create the database in pgAdmin, or with psql (on Windows `psql` may not be on PATH, so use the full path):

```powershell
& "C:\Program Files\PostgreSQL\18\bin\psql.exe" -U postgres -c "CREATE DATABASE rest_api;"
```

Set `DATABASE_URL` in `.env`, then create tables and sample rows:

```bash
python scripts/init_db.py --seed
```

```text
Database ready (with sample data).
```

Run the server:

```powershell
$env:STORAGE = "postgres"
python -m app.main
```

Filters are executed by SQL:

```bash
curl.exe -s "http://127.0.0.1:8000/products?min_price=10&max_price=40&in_stock=true&sort=price"
```

Search text is just text (not SQL). This request returns zero matches and does not drop anything:

```bash
curl.exe -s "http://127.0.0.1:8000/products?search=%27%3B%20DROP%20TABLE%20products%3B--"
```

Bulk with a bad category rolls back the whole batch (the service checks categories first and answers 422):

```json
{"error": {"code": "validation_error", "message": "Validation failed", "details": {"items[1]": {"category_id": "category does not exist"}}}}
```

## Testing instructions

`tests/test_api_postgres.py`, class `PostgresApiTests` (inherits all of `ApiCases`):

- `test_health_shows_postgres`
- `test_repository_bulk_rolls_back_on_database_error`: calls `PgProductRepository.create_many` directly with item C using category 999, expects `ValidationError`, then checks the table has 0 rows. This proves the **database** rolled back (the service would have caught it earlier).
- `test_reports` (stage 8)
- `test_sql_injection_attempt_is_just_text`

These tests are skipped automatically (`@unittest.skipUnless(database_is_reachable(), ...)`) when no database is reachable.

**Warning:** `setUp` calls `init_database(DATABASE_URL, seed=False)`, which runs `schema.sql` and **drops both tables before every test**. Set `TEST_DATABASE_URL` to a separate database. If it is not set, `DATABASE_URL` is used.

```bash
python -m unittest tests.test_api_postgres -v
```

## Limitations and possible improvements

- No migration tool. `schema.sql` drops and recreates everything. Real projects use Alembic, Flyway, or similar.
- `Decimal` is converted to `float` in the JSON response (stage 2).
- Pagination uses `LIMIT/OFFSET`, which gets slow on very large offsets. Keyset pagination is faster.
- `COUNT(*)` and the page query run as two statements in one transaction with the default isolation, so rows may change between them.
- `search` with `ILIKE '%text%'` cannot use a normal index. Use full-text search or `pg_trgm` for big tables.
- Category names are case-sensitive unique in PostgreSQL but case-insensitive in JSON mode.
- Pool size is not tuned for your CPU/DB limits. `POOL_MAX` defaults to 10.
- Single connection string, no read replicas, no SSL options shown.

## Express.js comparison

| Idea | Express / node-postgres | This project |
|---|---|---|
| Pool | `new pg.Pool({max: 10})` | `ConnectionPool(min_size, max_size)` |
| Borrow a connection | `pool.query(...)` or `pool.connect()` | `with pool.connection() as conn:` |
| Placeholders | `$1, $2` with an array | `%s` with a tuple or list |
| Transaction | manual `BEGIN` / `COMMIT` / `ROLLBACK` | commit on normal exit of `with`, rollback on exception |
| Rows | objects by default | tuples by default; `dict_row` here makes them dicts |
| ORM | Sequelize / Prisma / Knex | none, raw SQL on purpose |
| Unique violation | error code `23505` | `psycopg.errors.UniqueViolation` |
