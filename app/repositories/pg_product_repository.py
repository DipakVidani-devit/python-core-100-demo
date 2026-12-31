"""Products in PostgreSQL.

Safe SQL rules used here:
- values always go through %s placeholders,
- WHERE is built by joining FIXED text fragments (never user text),
- sort column and direction come from the whitelist dicts below.
"""

import psycopg.errors

from app.models.product import Product
from core.errors import ValidationError

COLUMNS = "id, name, description, price, stock, category_id, created_at, updated_at"
SORT_COLUMNS = {"name": "name", "price": "price", "created_at": "created_at"}
SORT_ORDERS = {"asc": "ASC", "desc": "DESC"}
# Columns that update() may change. Fixed list, not taken from the request.
UPDATE_COLUMNS = ("name", "description", "price", "stock", "category_id")


def _escape_like(text):
    # % and _ are wildcards in LIKE; make them match themselves.
    text = text.replace("\\", "\\\\")
    text = text.replace("%", "\\%")
    return text.replace("_", "\\_")


def _build_where(filters):
    """Return (sql_text, params). Example: (" WHERE price >= %s AND stock > 0", [Decimal("5")])"""
    parts = []
    params = []
    if "category_id" in filters:
        parts.append("category_id = %s")
        params.append(filters["category_id"])
    if "min_price" in filters:
        parts.append("price >= %s")
        params.append(filters["min_price"])
    if "max_price" in filters:
        parts.append("price <= %s")
        params.append(filters["max_price"])
    if "in_stock" in filters:
        if filters["in_stock"]:
            parts.append("stock > 0")
        else:
            parts.append("stock = 0")
    if "search" in filters:
        parts.append("(name ILIKE %s OR description ILIKE %s)")
        pattern = "%" + _escape_like(filters["search"]) + "%"
        params.append(pattern)
        params.append(pattern)
    if len(parts) == 0:
        return "", params
    return " WHERE " + " AND ".join(parts), params


def _bad_category(index=None):
    details = {"category_id": "category does not exist"}
    if index is not None:
        details = {"items[%d]" % index: details}
    return ValidationError("Validation failed", details)


class PgProductRepository:
    def __init__(self, pool):
        self.pool = pool

    def find_all(self, filters, sort, order, limit, offset):
        """Return (products, total). sort/order must be keys of the whitelist dicts."""
        where_sql, params = _build_where(filters)
        order_sql = SORT_COLUMNS[sort] + " " + SORT_ORDERS[order]
        with self.pool.connection() as conn:
            total = conn.execute(
                "SELECT COUNT(*) AS total FROM products" + where_sql, params
            ).fetchone()["total"]
            rows = conn.execute(
                "SELECT "
                + COLUMNS
                + " FROM products"
                + where_sql
                + " ORDER BY "
                + order_sql
                + ", id ASC LIMIT %s OFFSET %s",
                params + [limit, offset],
            ).fetchall()
        products = []
        for row in rows:
            products.append(Product.from_dict(row))
        return products, total

    def find_by_id(self, product_id):
        with self.pool.connection() as conn:
            row = conn.execute(
                "SELECT " + COLUMNS + " FROM products WHERE id = %s", (product_id,)
            ).fetchone()
        if row is None:
            return None
        return Product.from_dict(row)

    def create(self, clean):
        return self.create_many([clean])[0]

    def create_many(self, clean_items):
        """Insert all products in ONE transaction.

        Everything inside the `with pool.connection()` block is one transaction.
        If any insert raises, psycopg rolls back ALL of them (item 1-2 are undone
        when item 3 fails). If the block ends normally it commits once.
        """
        created = []
        index = 0
        with self.pool.connection() as conn:
            for clean in clean_items:
                try:
                    row = conn.execute(
                        "INSERT INTO products (name, description, price, stock, category_id) "
                        "VALUES (%s, %s, %s, %s, %s) RETURNING " + COLUMNS,
                        (
                            clean["name"],
                            clean["description"],
                            clean["price"],
                            clean["stock"],
                            clean["category_id"],
                        ),
                    ).fetchone()
                except psycopg.errors.ForeignKeyViolation:
                    if len(clean_items) == 1:
                        raise _bad_category()
                    raise _bad_category(index)
                created.append(Product.from_dict(row))
                index += 1
        return created

    def update(self, product_id, clean):
        """Update the fields present in `clean`. Return the product or None if not found."""
        set_parts = []
        params = []
        for column in UPDATE_COLUMNS:
            if column in clean:
                set_parts.append(column + " = %s")
                params.append(clean[column])
        set_parts.append("updated_at = now()")
        params.append(product_id)
        try:
            with self.pool.connection() as conn:
                row = conn.execute(
                    "UPDATE products SET "
                    + ", ".join(set_parts)
                    + " WHERE id = %s RETURNING "
                    + COLUMNS,
                    params,
                ).fetchone()
        except psycopg.errors.ForeignKeyViolation:
            raise _bad_category()
        if row is None:
            return None
        return Product.from_dict(row)

    def delete(self, product_id):
        with self.pool.connection() as conn:
            cursor = conn.execute("DELETE FROM products WHERE id = %s", (product_id,))
            return cursor.rowcount > 0

    def count_by_category(self, category_id):
        with self.pool.connection() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS total FROM products WHERE category_id = %s",
                (category_id,),
            ).fetchone()
        return row["total"]
