"""Category model: a plain data holder."""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class Category:
    id: int
    name: str
    description: Optional[str]
    created_at: datetime

    @classmethod
    def from_dict(cls, data):
        # Build a Category from a PostgreSQL row (a dict).
        return cls(data["id"], data["name"], data["description"], data["created_at"])

    def to_dict(self):
        # For API responses. The JSON encoder in core handles datetime.
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "created_at": self.created_at,
        }
