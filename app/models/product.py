"""Product model: a plain data holder. Price is a Decimal (never float) for money."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Optional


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
        # Build a Product from a PostgreSQL row (a dict).
        return cls(
            id=data["id"],
            name=data["name"],
            description=data["description"],
            price=Decimal(str(data["price"])),
            stock=data["stock"],
            category_id=data["category_id"],
            created_at=data["created_at"],
            updated_at=data["updated_at"],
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
