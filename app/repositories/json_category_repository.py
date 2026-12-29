"""Categories stored in <JSON_DATA_DIR>/categories.json.

Method names match PgCategoryRepository, so services work with either one.
"""
import os
import threading
from datetime import datetime, timezone

from app.models.category import Category
from app.repositories.json_file import JsonFile
from core.errors import Conflict


class JsonCategoryRepository:
    def __init__(self, data_dir):
        self.file = JsonFile(os.path.join(data_dir, "categories.json"))
        self.lock = threading.Lock()  # one thread at a time does read-modify-write

    def find_all(self, limit, offset):
        """Return (categories, total) ordered by id."""
        with self.lock:
            data = self.file.read()
        total = len(data["items"])
        page_items = data["items"][offset:offset + limit]
        categories = []
        for item in page_items:
            categories.append(Category.from_dict(item))
        return categories, total

    def find_by_id(self, category_id):
        with self.lock:
            data = self.file.read()
        for item in data["items"]:
            if item["id"] == category_id:
                return Category.from_dict(item)
        return None

    def create(self, clean):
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

    def update(self, category_id, clean):
        """Return the updated category, or None if the id does not exist."""
        with self.lock:
            data = self.file.read()
            for item in data["items"]:
                if item["id"] == category_id:
                    self._check_unique_name(data, clean["name"], category_id)
                    item["name"] = clean["name"]
                    item["description"] = clean["description"]
                    self.file.write(data)
                    return Category.from_dict(item)
        return None

    def delete(self, category_id):
        """Return True if deleted, False if the id does not exist."""
        with self.lock:
            data = self.file.read()
            kept = []
            for item in data["items"]:
                if item["id"] != category_id:
                    kept.append(item)
            if len(kept) == len(data["items"]):
                return False
            data["items"] = kept
            self.file.write(data)
        return True

    def _check_unique_name(self, data, name, own_id):
        # Case-insensitive on purpose (PostgreSQL's UNIQUE is case-sensitive here).
        for item in data["items"]:
            if item["id"] != own_id and item["name"].lower() == name.lower():
                raise Conflict("Category name already exists", {"name": name})
