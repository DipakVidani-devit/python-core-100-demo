# Stage 6: JSON File Storage

## Objective and purpose

Before using a real database, store data in plain JSON files. This is the simplest persistent storage, and it shows what a database is really solving: safe writes, concurrent access, filtering, sorting, and paging.

Enable it with `STORAGE=json` (the default).

## Concepts introduced

- **Repository pattern**: a class that hides how data is stored behind methods like `find_by_id` and `create`.
- **Atomic file write**: write to a temp file, then swap it in with `os.replace`.
- **Thread safety**: `threading.Lock` around read-modify-write.
- **Auto-increment id**: a `next_id` counter kept in the file.
- **In-memory filtering, sorting and paging.**

## Files created or modified

| File | Role |
|---|---|
| `app/repositories/json_file.py` | `JsonFile`: read and write one JSON file safely. |
| `app/repositories/json_category_repository.py` | `JsonCategoryRepository` |
| `app/repositories/json_product_repository.py` | `JsonProductRepository`, `_matches()` filter helper |
| `app/models/*.py` | `to_storage_dict()` and `from_dict()` used here (stage 4) |

Data files are created under `JSON_DATA_DIR` (default `data/`): `categories.json` and `products.json`. The folder is in `.gitignore`.

## Step-by-step implementation explanation

### Step 1: the file format

Each file looks like:

```json
{"next_id": 3, "items": [ ... ]}
```

A missing file is treated as empty:

```python
def read(self):
    if not os.path.exists(self.path):
        return {"next_id": 1, "items": []}
    with open(self.path, encoding="utf-8") as json_file:
        return json.load(json_file)
```

### Step 2: atomic writes

```python
def write(self, data):
    folder = os.path.dirname(self.path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    temp_path = self.path + ".tmp"
    with open(temp_path, "w", encoding="utf-8") as json_file:
        json.dump(data, json_file, indent=2)
    os.replace(temp_path, self.path)
```

If the program crashes while writing, only `products.json.tmp` is damaged. The real file is untouched. `os.replace` swaps the file in one step. `tests/test_api_json.py::test_data_is_written_to_files` asserts the `.tmp` file is gone afterward.

### Step 3: a lock around every read-modify-write

```python
class JsonCategoryRepository:
    def __init__(self, data_dir):
        self.file = JsonFile(os.path.join(data_dir, "categories.json"))
        self.lock = threading.Lock()  # one thread at a time does read-modify-write
```

Remember the server uses one thread per request (stage 2). Without the lock, two simultaneous creates could read the same `next_id` and one write would overwrite the other.

### Step 4: CRUD

Create (`JsonCategoryRepository.create`):

```python
with self.lock:
    data = self.file.read()
    self._check_unique_name(data, clean["name"], None)
    category = Category(
        id=data["next_id"],
        name=clean["name"],
        description=clean["description"],
        created_at=datetime.now(timezone.utc),
    )
    data["next_id"] += 1
    data["items"].append(category.to_storage_dict())
    self.file.write(data)
return category
```

Read, update and delete follow the same pattern. `update` returns `None` when the id is unknown. `delete` returns `True` or `False`.

### Step 5: unique names

`_check_unique_name` compares names with `.lower()`, so `"books"` and `"Books"` conflict (409). A code comment points out this is case-insensitive on purpose, while the PostgreSQL `UNIQUE` constraint is case-sensitive. This is one place where the two storages behave differently.

### Step 6: filter, sort, page in Python

`JsonProductRepository.find_all` loads everything, filters with `_matches`, sorts, and slices:

```python
matching.sort(key=lambda product: getattr(product, sort), reverse=(order == "desc"))
total = len(matching)
return matching[offset:offset + limit], total
```

`sort` is one of `name`, `price`, `created_at` (validated in stage 4). `_matches` implements `category_id`, `min_price`, `max_price`, `in_stock` (`stock > 0` or not), and `search` (case-insensitive substring in name plus description).

### Step 7: bulk create

`create_many` assigns ids for all items and calls `self.file.write(data)` **once**. Because items were validated earlier and there is one write, it is all-or-nothing in practice:

```python
with self.lock:
    data = self.file.read()
    now = datetime.now(timezone.utc)
    for clean in clean_items:
        ...
    self.file.write(data)
```

`create` is just `self.create_many([clean])[0]`.

## How it works internally

```text
POST /products
     |
     v
JsonProductRepository.create_many
     |
  with self.lock:
     |-- JsonFile.read()  -> {"next_id": 4, "items": [...]}
     |-- append new item (price stored as string "1.50", dates as ISO text)
     |-- next_id += 1
     |-- JsonFile.write()
              |-- write data/products.json.tmp
              |-- os.replace(tmp, products.json)   (atomic)
```

Reading: `find_all` takes the lock only while reading the file, then does filtering and sorting on its own copy.

## How components communicate

```text
ProductService --find_all(filters, sort, order, limit, offset)--> JsonProductRepository
                                                                        |
                                                                 JsonFile.read/write
                                                                        |
                                                                 data/products.json
```

The service calls the same method names it would call on the PostgreSQL repository. `find_all` returns `(products, total)` so the route can build pagination metadata.

## Practical examples

Start in JSON mode:

```bash
python -m app.main
```

Create a category and a product, then list:

```bash
curl.exe -s -X POST http://127.0.0.1:8000/categories -H "Content-Type: application/json" -d "@cat.json"
```

with `cat.json` = `{"name": "Books", "description": "Printed books"}`:

```json
{"id": 1, "name": "Books", "description": "Printed books", "created_at": "2026-12-29T09:03:52.729382+00:00"}
```

```bash
curl.exe -s "http://127.0.0.1:8000/products?sort=price&order=desc&per_page=5"
```

```json
{"data": [{"id": 1, "name": "Pen", "description": null, "price": 1.5, "stock": 5, "category_id": 1, "created_at": "2026-12-29T09:03:52.802155+00:00", "updated_at": "2026-12-29T09:03:52.802155+00:00"}], "pagination": {"page": 1, "per_page": 5, "total": 1, "total_pages": 1}}
```

Stored in `data/products.json` (note price as a string):

```json
{
  "next_id": 2,
  "items": [
    {"id": 1, "name": "Pen", "description": null, "price": "1.50", "stock": 5, "category_id": 1, ... }
  ]
}
```

(Formatting is shortened here. The real file is written with `indent=2`.)

## Testing instructions

`tests/test_api_json.py`, class `JsonApiTests` (uses a temporary folder as `JSON_DATA_DIR` for each test):

- inherits every case from `ApiCases` in `tests/api_cases.py`
- `test_health_shows_json_storage`
- `test_reports_are_501`
- `test_data_is_written_to_files`

```bash
python -m unittest tests.test_api_json -v
```

No database is needed for these tests.

## Limitations and possible improvements

- Whole file is read and written on every call (`shortcut:` in `json_file.py`). It slows down as data grows.
- Works with **one server process** only. The `threading.Lock` does not protect against two processes.
- No real transactions across the two files (categories and products). That is why category delete is check-then-delete.
- No indexes. Every lookup is a linear scan.
- Filtering and sorting happen in Python memory.
- Case-insensitive category uniqueness differs from PostgreSQL's case-sensitive `UNIQUE`.
- A crash after the temp file is written but before `os.replace` leaves a stray `.tmp` file (harmless, overwritten next time).
- There is no foreign key. "Category must exist" and "category has no products" are enforced only by the service rules (stage 5).

## Express.js comparison

| Idea | Express/Node | This project |
|---|---|---|
| Quick JSON storage | `fs.readFile` / `fs.writeFile`, or `lowdb` | `JsonFile.read` / `write` |
| Atomic write | `write-file-atomic` package | temp file + `os.replace` |
| Concurrency | single thread; async interleaving still needs care | `threading.Lock` (threads are real here) |
| Repository | module exporting `findById`, `create`, ... | class with the same method names |
| Auto id | `Date.now()` / uuid / counter | `next_id` in the file |
