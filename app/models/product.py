"""Product model: a plain data holder. Price is a Decimal (never float) for money."""
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Optional


def _to_datetime(value):
    if isinstance(value, str):
        return datetime.fromisoformat(value)
    return value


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

    @classmethod
    def from_dict(cls, data):
        # Works for a PostgreSQL row (dict) and for a JSON file entry (dict).
        return cls(
            id=data["id"],
            name=data["name"],
            description=data["description"],
            price=Decimal(str(data["price"])),
            stock=data["stock"],
            category_id=data["category_id"],
            created_at=_to_datetime(data["created_at"]),
            updated_at=_to_datetime(data["updated_at"]),
        )

    def to_dict(self):
        # For API responses. The JSON encoder in core handles Decimal and datetime.
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "price": self.price,
            "stock": self.stock,
            "category_id": self.category_id,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    def to_storage_dict(self):
        # For the JSON file: price as string keeps cents exact, dates as ISO text.
        data = self.to_dict()
        data["price"] = str(self.price)
        data["created_at"] = self.created_at.isoformat()
        data["updated_at"] = self.updated_at.isoformat()
        return data
