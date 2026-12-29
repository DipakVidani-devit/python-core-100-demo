# Stage 4: Models and Validation

## Objective and purpose

Never trust data from a client. This stage introduces:

- **models**: plain Python classes that describe what a Product and a Category are,
- **validators**: functions that check and clean incoming JSON before any business logic or database code sees it.

## Concepts introduced

- **Dataclass**: a class whose `__init__` is generated from field annotations.
- **`to_dict` / `from_dict`**: converting between objects and plain dictionaries.
- **Validate, then clean**: validators return a *clean dict* (trimmed strings, `Decimal` prices, defaults filled in) or raise `ValidationError` (422).
- **Collect all errors**: report every bad field in one response, not just the first.
- **Full (PUT) vs partial (PATCH) validation.**
- **Query validation**: filters, sort, and paging are validated the same way.

## Files created or modified

| File | Role |
|---|---|
| `app/models/category.py` | `Category` dataclass. |
| `app/models/product.py` | `Product` dataclass, `_to_datetime` helper. |
| `app/validators/category_validator.py` | `validate_create`, `validate_update`. |
| `app/validators/product_validator.py` | `validate_create`, `validate_update`, `validate_patch`, `validate_bulk`, `validate_list_query`. |
| `tests/test_validators.py` | `ProductValidatorTests`, `CategoryValidatorTests`. |

## Step-by-step implementation explanation

### Step 1: the models

```python
@dataclass
class Product:
    id: int
    name: str
    description: Optional[str]
    price: Decimal
    stock: int
    category_id: Optional[int]
    created_at: datetime
    updated_at: datetime
```

`price` is a `Decimal`, never a `float`, because money should not have binary rounding errors.

Each model has three helpers:

- `from_dict(data)`: build an object from a PostgreSQL row (a dict) or a JSON-file entry. It converts ISO strings back to `datetime`, and for `Product` it does `Decimal(str(data["price"]))`.
- `to_dict()`: for API responses. It keeps `Decimal` and `datetime` as they are, because `AppJSONEncoder` (stage 2) handles them.
- `to_storage_dict()`: for the JSON file only. `price` becomes a string and dates become ISO text, so the file contains only plain JSON types.

### Step 2: field checkers

Each `_check_x` function in `app/validators/product_validator.py` returns `(clean_value, error_message)`. Exactly one of the two is `None`.

```python
def _check_stock(value):
    if isinstance(value, bool) or not isinstance(value, int):
        return None, "must be an integer"
    if value < 0:
        return None, "must be >= 0"
    if value > MAX_STOCK:
        return None, "must be <= %d" % MAX_STOCK
    return value, None
```

A subtle point is the `isinstance(value, bool)` check. In Python, `True` is an `int`, so without it `{"stock": true}` would be accepted as `1`.

`_check_price` accepts int, float, or string, converts through `Decimal(str(value).strip())`, and rejects: bools, non-numbers, non-finite values, negatives, values over `MAX_PRICE` (`99999999.99`, matching `NUMERIC(10,2)`), and more than two decimal places.

Limits live in constants: `MAX_NAME = 200`, `MAX_DESCRIPTION = 2000`, `MAX_STOCK = 2147483647`, `MAX_BULK_ITEMS = 100`. Category limits are `MAX_NAME = 100` and `MAX_DESCRIPTION = 500`.

### Step 3: combine checkers

`_validate_fields(data, partial)` loops over the `CHECKERS` dict:

```python
CHECKERS = {
    "name": _check_name,
    "description": _check_description,
    "price": _check_price,
    "stock": _check_stock,
    "category_id": _check_category_id,
}
REQUIRED_FIELDS = ("name", "price")
```

- Unknown keys are errors (`"unknown field"`).
- A present field is run through its checker.
- A missing field is an error when it is in `REQUIRED_FIELDS` and `partial` is false. Otherwise a missing field gets its default from `DEFAULTS = {"description": None, "stock": 0, "category_id": None}` (only when not partial).
- If `partial` and the body is empty, the error is `{"body": "at least one field is required"}`.
- All errors are collected into one dict, then raised once:

```python
if errors:
    raise ValidationError("Validation failed", errors)
return clean
```

### Step 4: one function per HTTP verb

```python
def validate_create(data):  return _validate_fields(data, partial=False)   # POST
def validate_update(data):  return _validate_fields(data, partial=False)   # PUT
def validate_patch(data):   return _validate_fields(data, partial=True)    # PATCH
```

(Written on separate lines in the real file.) PUT replaces the whole product, so omitted optional fields fall back to defaults. For example, `stock` goes back to `0`. PATCH only validates and returns what was sent.

### Step 5: bulk validation

`validate_bulk(data)` requires a non-empty JSON array of at most 100 items. It validates each item with `validate_create` and keys the errors by position:

```python
errors["items[%d]" % index] = error.details
```

### Step 6: validating the query string

`validate_list_query(query)` checks `category_id`, `min_price`, `max_price` (and `min_price <= max_price`), `in_stock` (`true/false/1/0`), `search`, `sort` (one of `name`, `price`, `created_at`), `order` (`asc` or `desc`), plus `page` and `per_page` through `parse_pagination`. It returns:

```python
{"filters": filters, "sort": sort, "order": order,
 "page": page, "per_page": per_page, "limit": per_page, "offset": offset}
```

Because the sort column is checked against a fixed tuple here, the repositories can use it safely (stage 7).

### Category validation

`app/validators/category_validator.py` follows the same pattern for `name` (required) and `description` (optional). `validate_update` just calls `validate_create` because `PUT /categories/{id}` replaces the whole category. Categories have no PATCH route.

## How it works internally

```text
raw JSON bytes
     |
     v
request.json()  ---- invalid JSON ----> BadRequest (400)
     |
     v  Python dict / list
validate_create(data)
     |-- unknown keys? -------> errors["x"] = "unknown field"
     |-- each checker ---------> errors["price"] = "must be >= 0"
     |-- missing required? ----> errors["name"] = "is required"
     v
errors empty?  -- no --> raise ValidationError(details=errors)   (422)
     |
    yes
     v
clean dict: {"name": "Pen", "description": None, "price": Decimal("1.50"), "stock": 0, "category_id": None}
```

## How components communicate

```text
route handler --request.json()--> validator --clean dict--> service --> repository --> Product
                                     |
                                     +--raises ValidationError--> App.handle --> 422 JSON
```

Routes call validators. Services receive only clean data. Services and repositories never see raw client input.

## Practical examples

Success (the price `"1.50"` is trimmed and stored as a `Decimal`; the response prints it as `1.5`):

```bash
curl.exe -s -X POST http://127.0.0.1:8000/products -H "Content-Type: application/json" -d "@pen.json"
```

with `pen.json` = `{"name": "Pen", "price": "1.50", "stock": 5, "category_id": 1}`:

```json
{"id": 1, "name": "Pen", "description": null, "price": 1.5, "stock": 5, "category_id": 1, "created_at": "2026-12-29T09:03:52.802155+00:00", "updated_at": "2026-12-29T09:03:52.802155+00:00"}
```

Several errors at once (422):

```json
{"error": {"code": "validation_error", "message": "Validation failed", "details": {"name": "is required", "price": "must be >= 0", "stock": "must be an integer"}}}
```

Bulk error with item position:

```json
{"error": {"code": "validation_error", "message": "Validation failed", "details": {"items[1]": {"price": "is required"}}}}
```

Bad query parameter:

```bash
curl.exe -s "http://127.0.0.1:8000/products?page=abc"
```

```json
{"error": {"code": "validation_error", "message": "Invalid parameter", "details": {"page": "must be an integer"}}}
```

## Testing instructions

`tests/test_validators.py`:

- `ProductValidatorTests`: `test_create_ok_with_defaults`, `test_create_collects_all_errors`, `test_bad_values`, `test_zero_price_and_null_category_ok`, `test_update_requires_full_body`, `test_patch_partial`, `test_bulk_reports_item_index`, `test_list_query_defaults`, `test_list_query_filters`, `test_list_query_errors`
- `CategoryValidatorTests`: `test_ok`, `test_errors`

```bash
python -m unittest tests.test_validators -v
```

## Limitations and possible improvements

- Validation is hand written. A schema library (pydantic, marshmallow, or Zod/Joi on the Node side) would remove repetition.
- `_check_name`/`_check_description` are duplicated between the product and category validators.
- Query-string prices (`min_price`, `max_price`) reuse `_check_price`, so they must have at most 2 decimal places and be >= 0.
- `validate_list_query` raises pagination errors (from `parse_pagination`) separately and before the other query errors, so a request with a bad `page` and a bad `sort` reports only `page` first.
- Models are not enforced when created: `Product(...)` does not re-validate.
- Prices are sent back as JSON numbers (floats), see stage 2.

## Express.js comparison

| Idea | Express | This project |
|---|---|---|
| Validation | `joi`, `zod`, `express-validator` | hand-written `validate_*` functions |
| Where it runs | middleware or inside the handler | inside the route handler, before the service |
| Error list | one object per failing field | `details` dict `{field: message}` |
| Model class | Mongoose schema / TS interface | `@dataclass` |
| JSON-to-object | `JSON.parse` gives plain objects | `from_dict` builds typed objects (with `Decimal`, `datetime`) |
| Partial update | PATCH handler picks fields manually | `validate_patch` with `partial=True` |
