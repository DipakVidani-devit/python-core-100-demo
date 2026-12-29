"""Products stored in <JSON_DATA_DIR>/products.json.

Method names match PgProductRepository, so services work with either one.
Filtering, sorting and paging all happen in Python (the database does it in PG mode).
"""
import os
import threading
from datetime import datetime, timezone

from app.models.product import Product
from app.repositories.json_file import JsonFile


def _matches(product, filters):
    if "category_id" in filters and product.category_id != filters["category_id"]:
        return False
    if "min_price" in filters and product.price < filters["min_price"]:
        return False
    if "max_price" in filters and product.price > filters["max_price"]:
        return False
    if "in_stock" in filters:
        has_stock = product.stock > 0
        if has_stock != filters["in_stock"]:
            return False
    if "search" in filters:
        term = filters["search"].lower()
        text = product.name.lower() + " " + (product.description or "").lower()
        if term not in text:
            return False
    return True


class JsonProductRepository:
    def __init__(self, data_dir):
        self.file = JsonFile(os.path.join(data_dir, "products.json"))
        self.lock = threading.Lock()

    def find_all(self, filters, sort, order, limit, offset):
        """Return (products, total). sort/order are already validated by the caller."""
        with self.lock:
            data = self.file.read()
        matching = []
        for item in data["items"]:
            product = Product.from_dict(item)
            if _matches(product, filters):
                matching.append(product)
        # Items are stored in id order, and sort() is stable, so ties keep id order.
        matching.sort(key=lambda product: getattr(product, sort), reverse=(order == "desc"))
        total = len(matching)
        return matching[offset:offset + limit], total

    def find_by_id(self, product_id):
        with self.lock:
            data = self.file.read()
        for item in data["items"]:
            if item["id"] == product_id:
                return Product.from_dict(item)
        return None

    def create(self, clean):
        return self.create_many([clean])[0]

    def create_many(self, clean_items):
        """Add all products with ONE file write. Items were validated before, so all-or-nothing."""
        created = []
        with self.lock:
            data = self.file.read()
            now = datetime.now(timezone.utc)
            for clean in clean_items:
                product = Product(
                    id=data["next_id"],
                    name=clean["name"],
                    description=clean["description"],
                    price=clean["price"],
                    stock=clean["stock"],
                    category_id=clean["category_id"],
                    created_at=now,
                    updated_at=now,
                )
                data["next_id"] += 1
                data["items"].append(product.to_storage_dict())
                created.append(product)
            self.file.write(data)
        return created

    def update(self, product_id, clean):
        """Apply the fields in `clean` (full for PUT, partial for PATCH).
        Return the product, or None if the id does not exist."""
        with self.lock:
            data = self.file.read()
            for item in data["items"]:
                if item["id"] == product_id:
                    product = Product.from_dict(item)
                    for field, value in clean.items():
                        setattr(product, field, value)
                    product.updated_at = datetime.now(timezone.utc)
                    position = data["items"].index(item)
                    data["items"][position] = product.to_storage_dict()
                    self.file.write(data)
                    return product
        return None

    def delete(self, product_id):
        with self.lock:
            data = self.file.read()
            kept = []
            for item in data["items"]:
                if item["id"] != product_id:
                    kept.append(item)
            if len(kept) == len(data["items"]):
                return False
            data["items"] = kept
            self.file.write(data)
        return True

    def count_by_category(self, category_id):
        with self.lock:
            data = self.file.read()
        count = 0
        for item in data["items"]:
            if item["category_id"] == category_id:
                count += 1
        return count
