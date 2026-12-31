"""Categories in PostgreSQL. All SQL uses %s placeholders; values are never pasted into the text."""

import psycopg.errors

from app.models.category import Category
from core.errors import Conflict

COLUMNS = "id, name, description, created_at"


class PgCategoryRepository:
    def __init__(self, pool):
        self.pool = pool

    def find_all(self, limit, offset):
        """Return (categories, total) ordered by id."""
        with self.pool.connection() as conn:
            total = conn.execute("SELECT COUNT(*) AS total FROM categories").fetchone()[
                "total"
            ]
            rows = conn.execute(
                "SELECT " + COLUMNS + " FROM categories ORDER BY id LIMIT %s OFFSET %s",
                (limit, offset),
            ).fetchall()
        categories = []
        for row in rows:
            categories.append(Category.from_dict(row))
        return categories, total

    def find_by_id(self, category_id):
        with self.pool.connection() as conn:
            row = conn.execute(
                "SELECT " + COLUMNS + " FROM categories WHERE id = %s", (category_id,)
            ).fetchone()
        if row is None:
            return None
        return Category.from_dict(row)

    def create(self, clean):
        try:
            with self.pool.connection() as conn:
                row = conn.execute(
                    "INSERT INTO categories (name, description) VALUES (%s, %s) RETURNING "
                    + COLUMNS,
                    (clean["name"], clean["description"]),
                ).fetchone()
        except psycopg.errors.UniqueViolation:
            raise Conflict("Category name already exists", {"name": clean["name"]})
        return Category.from_dict(row)

    def update(self, category_id, clean):
        try:
            with self.pool.connection() as conn:
                row = conn.execute(
                    "UPDATE categories SET name = %s, description = %s WHERE id = %s RETURNING "
                    + COLUMNS,
                    (clean["name"], clean["description"], category_id),
                ).fetchone()
        except psycopg.errors.UniqueViolation:
            raise Conflict("Category name already exists", {"name": clean["name"]})
        if row is None:
            return None
        return Category.from_dict(row)

    def delete(self, category_id):
        try:
            with self.pool.connection() as conn:
                cursor = conn.execute(
                    "DELETE FROM categories WHERE id = %s", (category_id,)
                )
                deleted = cursor.rowcount > 0
        except psycopg.errors.RestrictViolation:
            # ON DELETE RESTRICT: products still point at this category.
            raise Conflict("Category still has products", {"id": category_id})
        return deleted
